"""Hälytystasot 1 (paperisignaali), 2 (ensimmäiset merkit), 4 (YVA-kynnys lähestyy) ja B (pysyvä muutos;
tietomallissa taso 5) (PLAN §11).

Hälytys on vihje tutkia asiaa, ei väite laittomuudesta. Tekstit pidetään neutraaleina.
Hälytyksen tietomalli (JSON) on sopimus käyttöliittymälle; kentät:
  id, alue, taso, tyyppi, otsikko, kuvaus, jatkotoimi, tapahtuma_pvm, pinta_ala_ha,
  pinta_alan_lahde (ilmoitettu|havaittu), korotukset[], prioriteetti (korkea|seuranta), hanke{}, todisteet[], geometria (GeoJSON, WGS84),
  menetelma, sekä tilasta: tyokalu_nki_ensin, tila, huomio, viimeksi_voimassa (vain säilytetyillä tason 4
  hälytyksillä, jotka eivät enää täytä ehtoa)"""
from __future__ import annotations

import functools
import json
import logging
import warnings
from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box, mapping

from . import config, yva

log = logging.getLogger(__name__)

PURPOSE = {1: "kasvatushakkuu", 2: "uudistushakkuu", 3: "erikoishakkuu", 4: "erikoishakkuu",
           5: "maankäyttömuodon muutos", 6: "metsätuhoalue"}  # koodisto 18.11.2020; 3-4 tarkistettava
PHASE = {"esiselvitys": "esiselvitys", "kaavoitus": "kaavoitus", "yva_vireilla": "YVA vireillä",
         "yva_paattynyt": "YVA päättynyt", "lupamenettely": "lupamenettely", "rakenteilla": "rakenteilla",
         "toiminnassa": "toiminnassa", "peruttu": "peruttu"}
METSAKESKUS_KARTTA = "https://www.metsakeskus.fi/fi/avoin-metsa-ja-luontotieto/aineistot-paikkatieto-ohjelmille/paikkatietoaineistot"  # Metsäkeskuksen avoimet paikkatietoaineistot (metsaan.fi/karttapalvelu poistui)


# ---------------------------------------------------------------- lähtötiedot

def projects_for(area: config.Area) -> list[dict]:
    ids = area.meta.get("rekisteri_ids", [])
    path = config.ROOT / "data" / "hankkeet" / "hankkeet.gpkg"
    if not ids or not path.exists():
        return []
    h = gpd.read_file(path, layer="hankkeet")
    h = h[h.id.isin(ids)]
    return [{"nimi": r.nimi, "kunta": r.kunta, "vaihe": r.vaihe, "vaihe_teksti": PHASE.get(r.vaihe, r.vaihe),
             "pinta_ala_ha": None if pd.isna(r.pinta_ala_ha) else float(r.pinta_ala_ha),
             "sijainti_tyyppi": r.sijainti_tyyppi,
             "lat": None if pd.isna(r.lat) else float(r.lat), "lon": None if pd.isna(r.lon) else float(r.lon),
             "rekisteri_url": r.rekisteri_url, "ensimmainen_paatos": _first_decisions().get(r.id),
             "yva": json.loads(r.yva) if isinstance(getattr(r, "yva", None), str) else None}
            for r in h.itertuples()]


@functools.lru_cache(maxsize=1)
def _first_decisions() -> dict[str, str]:
    """Hankkeen varhaisin rekisteriin kirjattu päätös (esim. kaavoitusaloitteen hyväksyminen): milloin hanke
    viimeistään oli julkisesti tiedossa. Uusimmasta rekisterin latauksesta."""
    files = sorted((config.ROOT / "data" / "hankkeet").glob("datakeskusrekisteri_*.json"))
    if not files:
        return {}
    out = {}
    for x in json.loads(files[-1].read_text(encoding="utf-8"))["hankkeet"]:
        ds = [d["pvm"][:10] for d in (x.get("paatokset") or []) if d.get("pvm")]
        if ds:
            out[x["hanke"]["id"]] = min(ds)
    return out


def first_known(projects: list[dict], asof: str | None = None) -> pd.Timestamp | None:
    """Varhaisin päivä, jolloin jokin alueen hankkeista oli tiedossa; None, jos jollakin hankkeella ei ole päätöksiä
    viimeistään asof-päivänä (silloin ei voi sanoa, että lupa edelsi hanketta). Takautuvassa ajossa myöhempiä
    päätöksiä ei vielä tunnettu."""
    ds = [d if d and (asof is None or d <= str(asof)[:10]) else None
          for d in (pr.get("ensimmainen_paatos") for pr in projects)]
    if not ds or not all(ds):
        return None
    return pd.Timestamp(min(ds), tz="UTC")


DECL_RAW = ["FORESTUSEDECLARATIONNUMBER", "AREA", "DECLARATIONARRIVALDATE", "UPDATETIME", "CUTTINGPURPOSE",
            "CUTTINGREALIZATIONPRACTICE", "DECLARATIONSTATE"]


def declarations_raw(area: config.Area) -> gpd.GeoDataFrame:
    """Metsänkäyttöilmoitusten kuviot. Tyhjää tasoa ei tallenneta (fetch_ref), joten alueella, jolla ilmoituksia ei
    ole lainkaan (Myllypuro, kaupunkialue), palautetaan tyhjä taulu."""
    import pyogrio

    path = area.cache_dir / "ref.gpkg"
    if not path.exists() or "metsankayttoilmoitukset" not in pyogrio.list_layers(path)[:, 0]:
        return gpd.GeoDataFrame({c: [] for c in DECL_RAW}, geometry=[], crs=area.crs)
    return gpd.read_file(path, layer="metsankayttoilmoitukset")


def declarations(area: config.Area) -> gpd.GeoDataFrame:
    """Ilmoitukset ilmoitusnumeroittain: kuviot yhdistetty, pinta-alat summattu."""
    d = declarations_raw(area)
    if d.empty:
        return gpd.GeoDataFrame({"FORESTUSEDECLARATIONNUMBER": [], "ha": [], "saapui": pd.to_datetime([], utc=True),
                                 "paivitetty": pd.to_datetime([], utc=True), "CUTTINGPURPOSE": [],
                                 "CUTTINGREALIZATIONPRACTICE": [], "DECLARATIONSTATE": []},
                                geometry=[], crs=d.crs)
    for c in ("DECLARATIONARRIVALDATE", "UPDATETIME"):
        d[c] = pd.to_datetime(d[c], utc=True)
    d = d[d.intersects(box(*area.bbox))]
    g = d.dissolve("FORESTUSEDECLARATIONNUMBER", aggfunc={
        "AREA": "sum", "DECLARATIONARRIVALDATE": "min", "UPDATETIME": "max",
        "CUTTINGPURPOSE": lambda s: sorted({int(v) for v in s.dropna()}),
        "CUTTINGREALIZATIONPRACTICE": lambda s: sorted({int(v) for v in s.dropna()}),
        "DECLARATIONSTATE": "first",
    }).reset_index()
    return g.rename(columns={"AREA": "ha", "DECLARATIONARRIVALDATE": "saapui", "UPDATETIME": "paivitetty"})


RYHTI_URL = "https://ryhti-palvelut.syke.fi"
CLASS = {"01": "vapaa-ajan asuinrakennus", "02": "toimisto-, tuotanto-, yhdyskuntatekniikan tai muu rakennus",
         "03": "talousrakennus", "04": "saunarakennus", "05": "pientalo", "06": "kerrostalo", "07": "julkinen rakennus"}
ACTION = {"01": "uusi rakennus", "02": "laajentaminen", "03": "uudelleen rakentamiseen verrattava muutostyö",
          "04": "muu muutostyö", "05": "purkaminen", "08": "maisemaa muuttava toimenpide"}


def permits(area: config.Area) -> gpd.GeoDataFrame:
    """Ryhdin rakentamisluvat (rakennuksittain). tunnettu = milloin lupa oli viimeistään nähtävissä:
    työkalun oma ensimmäinen havainto tai Ryhdin muokkausaikaleima, kumpi aiempi."""
    try:
        g = gpd.read_file(area.cache_dir / "ref.gpkg", layer="ryhti_lupa_rakennukset")
    except Exception:  # noqa: BLE001 - tasoa ei ole (aja `hakkuuvahti ref`)
        return gpd.GeoDataFrame(columns=["pvm", "tunnettu", "luokka", "toimenpide", "ala", "avain", "kunta"],
                                geometry=[], crs=area.crs)
    code = lambda s: s.map(lambda u: str(u).rsplit("/", 1)[-1] if isinstance(u, str) else None)  # noqa: E731
    known = pd.to_datetime(g["modified_timestamp_utc"], utc=True, errors="coerce")
    if "nahty_ensin" in g:
        known = pd.concat([known, pd.to_datetime(g["nahty_ensin"], utc=True, errors="coerce")], axis=1).min(axis=1)
    out = gpd.GeoDataFrame({
        "pvm": pd.to_datetime(g["decision_date"].str[:10], utc=True, errors="coerce"),
        "tunnettu": known,
        "luokka": code(g["main_purpose"]), "toimenpide": code(g["construction_action_type"]),
        "tila": code(g["status_of_construction_action"]),
        "ala": pd.to_numeric(g["gross_floor_area"], errors="coerce").fillna(0),
        "avain": g["building_key"].astype(str),
        "kunta": g["municipality_number"].astype(str) if "municipality_number" in g else None,
    }, geometry=g.geometry, crs=g.crs)
    return out.to_crs(area.crs)


def _permit_hits(perm, zone, p) -> gpd.GeoDataFrame:
    """Lupasignaaliin kelpaavat luvat vyöhykkeellä: uusi rakennus tai laajennus kelpaavassa luokassa,
    tai mikä tahansa luokka, jos toimenpide on esim. maisemaa muuttava."""
    if zone is None or zone.is_empty or perm.empty:
        return perm.iloc[0:0]
    q = perm[perm.pvm >= pd.Timestamp(str(p["l1_from"]), tz="UTC")]
    ok = (q.luokka.isin(p["l1b_classes"]) & q.toimenpide.isin(p["l1b_actions"])) | q.toimenpide.isin(p["l1b_any_actions"])
    q = q[ok]
    return q[q.within(zone)]


def permit_note(perm, zone, p) -> str:
    """Lause tasojen 2, 4 ja B kuvaukseen: onko vyöhykkeellä Ryhtiin kirjattuja rakentamislupia."""
    hits = _permit_hits(perm, zone, p)
    if len(hits):
        return (f" Hankevyöhykkeellä on {len(hits)} Ryhtiin kirjattua rakentamislupaa (yhteensä "
                f"{_fmt_ha(hits.ala.sum())} m² kerrosalaa, päätökset {_fmt_d(hits.pvm.min())}–{_fmt_d(hits.pvm.max())}).")
    return (" Hankevyöhykkeellä ei ole Ryhtiin kirjattuja rakentamislupia. Puuttuminen ei yksin todista, ettei lupaa "
            "tai ilmoitusta valmistelevista toimenpiteistä ole: sen voi tarkistaa kunnan rakennusvalvonnasta.")


def _was_forest(area, pts: gpd.GeoDataFrame, p) -> list[bool | None]:
    """Oliko luvan kohta metsää ennen lupapäätöstä: edeltävän kesän mediaani 30 m:n säteellä,
    NDVI >= l1b_forest_ndvi ja BSI <= l1b_forest_bsi. Metsämaski ei riitä (Vaalan heinittynyt kenttä on
    maskissa metsää), eikä pelkkä NDVI (heinikko on kesällä yhtä vihreä: NDVI 0,61 vs. metsä 0,8). None = ei tietoa."""
    from rasterio.transform import rowcol

    from . import pysyvyys
    from .change import read_band

    tif = area.out_dir / "muutos.tif"
    if not tif.exists():
        return [None] * len(pts)
    _, tr = read_band(tif, "metsa")
    months = config.params()["seasons"]["summer"]
    r_px = max(1, int(round(30 / config.params()["grid"]["resolution"])))
    out = []
    for r in pts.itertuples():
        s = pysyvyys.summer(area.name, r.pvm.year - 1 if r.pvm.month <= max(months) else r.pvm.year)
        if s is None:
            out.append(None)
            continue
        i, j = rowcol(tr, r.geometry.x, r.geometry.y)
        w = np.s_[max(0, i - r_px):i + r_px + 1, max(0, j - r_px):j + r_px + 1]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            nd = float(np.nanmedian(s[0][w])) if s[0][w].size else np.nan
            bs = float(np.nanmedian(s[1][w])) if s[1][w].size else np.nan
        out.append(None if np.isnan(nd) or np.isnan(bs)
                   else nd >= p["l1b_forest_ndvi"] and bs <= p["l1b_forest_bsi"])
    return out


def _other_municipality(grp, projects) -> str | None:
    """Toisen kunnan nimi, jos ryhmän kaikki luvat ovat eri kunnassa kuin alueen hankkeet (Heikinlaakso: korkean
    prioriteetin lupa oli Vantaan puolella pientaloalueella). Tarkastelualue on kaupungeissa usein kuntarajan yli."""
    if "kunta" not in grp or grp.kunta.isna().all():
        return None
    nums = config.kunnat()
    own = {nums.get(pr.get("kunta")) for pr in projects} - {None}
    luvat = set(grp.kunta.dropna())
    if not own or not luvat or luvat & own:
        return None
    names = {v: k for k, v in nums.items()}
    return ", ".join(sorted(names.get(n, n) for n in luvat))


def level1b(area, perm, decl, projects, p, asof) -> list[dict]:
    """Taso 1 (lupasignaali): tarkastelualueelle kirjattu rakentamislupa. Kajaanissa luvat (6/2025)
    olivat Ryhdissä viimeistään 9/2025, noin 5 kk ennen maankäyttömuodon muutosta koskevaa
    metsänkäyttöilmoitusta (PLAN §11)."""
    import hashlib

    # Koko tarkastelualue kuten tasolla 1: rekisterin sijainti voi olla kilometrien päässä (Kajaani 3,5 km),
    # ja hankevyöhyke syntyy usein vasta hakkuuilmoituksesta, jolloin lupasignaali ei olisi enää ennakkotieto.
    zone = project_zone(area, decl, projects, p, asof)
    hits = _permit_hits(perm, box(*area.bbox), p)
    out = []
    kor = _escalations(projects, p)
    hanke = projects[0]["nimi"] if projects else area.name
    vaihe = f" Hankkeen vaihe datakeskusrekisterissä: {projects[0]['vaihe_teksti']}." if projects else ""
    for grp in groups(hits, config.params()["cluster"]["buffer_m"]):
        m2 = float(grp.ala.sum())
        landscape = grp.toimenpide.isin(p["l1b_any_actions"]).any()
        if m2 < p["l1b_min_m2"] and not landscape:
            continue
        first = grp.sort_values(["pvm", "avain"]).iloc[0]
        anchor = hashlib.sha1(first.avain.encode()).hexdigest()[:10]
        lajit = ", ".join(sorted({f"{ACTION.get(r.toimenpide, r.toimenpide)} ({CLASS.get(r.luokka, r.luokka)})"
                                  for r in grp.itertuples()}))
        on_site = any(site.intersects(grp.union_all()) for site in register_sites(area, projects))
        in_zone = zone is not None and grp.union_all().intersects(zone)
        forest = _was_forest(area, grp, p)
        known = [f for f in forest if f is not None]
        # Seuranta, jos kaikki tunnetut kohdat olivat jo avointa maata: rakentamista, mutta ei metsän muuttamista
        open_land = bool(known) and not any(known)
        if not known:
            maa = " Luvan kohdan maanpeitettä ennen päätöstä ei voitu arvioida."
        elif open_land:
            maa = (" Luvan kohdat olivat jo ennen päätöstä avointa maata (Sentinel-2, kesän NDVI ja BSI), joten kyse ei "
                   "todennäköisesti ole metsän muuttamisesta; prioriteetti on seuranta.")
        else:
            maa = (f" Luvan kohdista {sum(known)}/{len(known)} oli ennen päätöstä metsää (Sentinel-2, kesän NDVI ja BSI).")
        # Lupa selvästi ennen kuin hanke oli tiedossa: luultavasti muu hanke (Petäjävesi: akkuvarasto)
        known_from = first_known(projects, asof)
        before = (known_from is not None
                  and grp.pvm.max() < known_from - pd.Timedelta(days=p.get("l1b_before_project_days", 90)))
        ennen = (f" Luvat on myönnetty yli {p.get('l1b_before_project_days', 90)} päivää ennen hankkeen ensimmäistä "
                 f"datakeskusrekisteriin kirjattua päätöstä ({_fmt_d(known_from)}). Ne voivat liittyä muuhun hankkeeseen "
                 f"tai hankkeen varhaiseen vaiheeseen; prioriteetti on seuranta." if before else "")
        muu_kunta = _other_municipality(grp, projects)
        kunta_teksti = (f" Luvat ovat eri kunnassa ({muu_kunta}) kuin hanke ({projects[0]['kunta']}), joten ne liittyvät "
                        "todennäköisesti muuhun rakentamiseen; prioriteetti on seuranta." if muu_kunta else "")
        d0, d1 = _fmt_d(grp.pvm.min()), _fmt_d(grp.pvm.max())
        paivat = f"Päätös {d0}" if d0 == d1 else f"Päätökset {d0}–{d1}"
        out.append({
            "id": f"{area.name}:1b:{anchor}",
            "alue": area.name, "taso": 1, "tyyppi": "lupasignaali",
            "otsikko": f"Rakentamislupia tarkastelualueella: {len(grp)} kpl, {_fmt_ha(m2)} m² ({hanke})",
            "kuvaus": (f"Rakennetun ympäristön tietojärjestelmään (Ryhti) on kirjattu hankkeen tarkastelualueelle {len(grp)} "
                       f"rakentamislupaa, yhteensä noin {_fmt_ha(m2)} m² kerrosalaa. {paivat}; toimenpiteet: {lajit}.{vaihe} Avoimesta luokituksesta ei näe "
                       f"rakennusten tarkkaa käyttötarkoitusta, eikä lupa kerro, onko rakentaminen alkanut.{maa}{ennen}{kunta_teksti}"),
            "jatkotoimi": ("Lupapäätökset ovat julkisia asiakirjoja: pyydä ne kunnan rakennusvalvonnasta. Selvitä, "
                           "liittyvätkö luvat hankkeeseen ja missä vaiheessa hankkeen YVA-menettely oli lupapäätösten aikaan."),
            "tapahtuma_pvm": str(grp.pvm.min().date()),
            "pinta_ala_ha": None, "pinta_alan_lahde": "ilmoitettu",
            "korotukset": kor + (["hankkeen_sijainnilla"] if on_site else [])
                          + (["hankevyohykkeella"] if in_zone else [])
                          + (["maisemaa_muuttava_toimenpide"] if landscape else [])
                          + (["metsamaalla"] if known and any(known) else []),
            "prioriteetti": "seuranta" if open_land or before or muu_kunta else "korkea",
            "ennen_hanketta": before, "toinen_kunta": muu_kunta,
            "hanke": projects, "geometria": _wgs(grp.union_all().buffer(25), area.crs),
            "todisteet": [{"lahde": "Ryhti, rakentamisluvat (Syke, CC BY 4.0)", "tunniste": None, "url": RYHTI_URL,
                           "kuvaus": f"päätös {_fmt_d(r.pvm)}, {ACTION.get(r.toimenpide, r.toimenpide)}, "
                                     f"{CLASS.get(r.luokka, r.luokka)}, {_fmt_ha(r.ala)} m²"}
                          for r in grp.sort_values("pvm").itertuples()],
            "menetelma": (f"Taso 1 (lupasignaali): Ryhdin rakentamisluvat tarkastelualueella, päätös {p['l1_from']} alkaen; "
                          f"luokka {p['l1b_classes']} ja toimenpide {p['l1b_actions']}, tai toimenpide {p['l1b_any_actions']}. "
                          f"Luvat ryhmitellään {config.params()['cluster']['buffer_m']} m:n etäisyydellä; ryhmä ≥ "
                          f"{p['l1b_min_m2']} m² kerrosalaa tai maisemaa muuttava toimenpide. Prioriteetti seuranta, jos kaikki "
                          f"kohdat olivat päätöstä edeltävänä kesänä avointa maata (30 m säteellä ei NDVI ≥ "
                          f"{p['l1b_forest_ndvi']} ja BSI ≤ {p['l1b_forest_bsi']}), tai jos luvat ovat yli "
                          f"{p.get('l1b_before_project_days', 90)} päivää vanhempia kuin hankkeen ensimmäinen päätös "
                          f"datakeskusrekisterissä, tai jos kaikki luvat ovat eri kunnassa kuin hanke (kuntanumero). Takautuvassa testissä lupa "
                          f"oletetaan tunnetuksi Ryhdin muokkausaikaleimasta (myöhäisin mahdollinen)."),
        })
    return out


def _qualifies(row, p: dict) -> bool:
    """Maankäyttömuodon muutos >= l1_luc_min_ha, muu (tavallinen metsätalous) vain >= l1_min_ha.
    Tavallisen metsätalouden hakkuut eivät ole kohde (PLAN, rajaus), mutta hyvin suuri hakkuu
    hankealueella nostetaan, koska hanke voi olla ilmoitettu tavallisena hakkuuna."""
    if _is_luc(row, p):
        return row.ha >= p["l1_luc_min_ha"]
    return row.ha >= p["l1_min_ha"]


def _is_luc(row, p: dict) -> bool:
    return bool(set(row.CUTTINGPURPOSE) & set(p["l1_cutting_purposes"])
                or set(row.CUTTINGREALIZATIONPRACTICE) & set(p["l1_realization_practices"]))


def _wgs(geom, crs) -> dict:
    return mapping(gpd.GeoSeries([geom], crs=crs).to_crs(4326).iloc[0].simplify(1e-5))


def _fmt_ha(v: float) -> str:
    return f"{v:,.0f}".replace(",", " ") if v >= 10 else f"{v:.1f}".replace(".", ",")


def _fmt_d(d) -> str:
    d = pd.Timestamp(d)
    return f"{d.day}.{d.month}.{d.year}"


# ---------------------------------------------------------------- tasot

def _escalations(projects: list[dict], p: dict) -> list[str]:
    out = []
    if any(yva.is_open(pr, p["yva_open_phases"]) for pr in projects):
        out.append("yva_kesken")
    return out


def level1(area, decl, projects, p, asof) -> list[dict]:
    out = []
    kor = _escalations(projects, p)
    hanke = projects[0]["nimi"] if projects else area.name
    for r in decl.itertuples():
        if r.saapui < pd.Timestamp(str(p["l1_from"]), tz="UTC") or not _qualifies(r, p):
            continue
        luc = _is_luc(r, p)
        tarkoitus = ", ".join(PURPOSE.get(c, str(c)) for c in r.CUTTINGPURPOSE) or "ei tiedossa"
        vaihe = f" Hankkeen vaihe datakeskusrekisterissä: {projects[0]['vaihe_teksti']}." if projects else ""
        out.append({
            "id": f"{area.name}:1:{r.FORESTUSEDECLARATIONNUMBER}",
            "alue": area.name, "taso": 1, "tyyppi": "paperisignaali",
            "otsikko": f"Metsänkäyttöilmoitus {_fmt_ha(r.ha)} ha {'hankealueelle' if projects else 'tarkastelualueelle'} ({hanke})",
            "kuvaus": (f"Metsäkeskukseen on {_fmt_d(r.saapui)} saapunut metsänkäyttöilmoitus "
                       f"{_fmt_ha(r.ha)} ha:n alueelle {'hankkeen ' if projects else ''}tarkastelualueella. Hakkuun tarkoitus: {tarkoitus}."
                       f"{vaihe} Ilmoitus on hakkuuaikomus, eikä se kerro, onko hakkuu toteutunut tai "
                       f"onko toimenpiteelle tarvittavat luvat."),
            "jatkotoimi": ("Selvitä, liittyykö ilmoitus hankkeeseen ja onko hankkeen ympäristövaikutusten "
                           "arviointi kesken. Tarvittaessa kysy kunnalta tai Lupa- ja valvontavirastolta."),
            "tapahtuma_pvm": str(r.saapui.date()),
            "pinta_ala_ha": round(float(r.ha), 1), "pinta_alan_lahde": "ilmoitettu",
            "korotukset": kor + (["maankayttomuodon_muutos"] if luc else []),
            "prioriteetti": "korkea",
            "hanke": projects, "geometria": _wgs(r.geometry, decl.crs),
            "todisteet": [{"lahde": "Suomen metsäkeskus, metsänkäyttöilmoitukset (CC BY 4.0)",
                           "tunniste": r.FORESTUSEDECLARATIONNUMBER, "url": METSAKESKUS_KARTTA,
                           "kuvaus": f"saapui {_fmt_d(r.saapui)}, tarkoitus-koodit {r.CUTTINGPURPOSE}, "
                                     f"toteuttamistapa-koodit {r.CUTTINGREALIZATIONPRACTICE}"}],
            "menetelma": ("Taso 1: ilmoitus tarkastelualueella; maankäyttömuodon muutos "
                          f"(tarkoitus {p['l1_cutting_purposes']} tai toteuttamistapa {p['l1_realization_practices']}) "
                          f"≥ {p['l1_luc_min_ha']} ha, tai muu ilmoitus ≥ {p['l1_min_ha']} ha."),
        })
    return out


def confirmed(area, band: str, geom, start, end) -> np.ndarray | None:
    """Pikselit, jotka vahvistuivat (kaista `band`) välillä ]start, end] ja ovat geometrian sisällä."""
    tif = area.out_dir / "muutos.tif"
    if not tif.exists():
        return None
    from rasterio import features

    from .change import read_band

    try:
        conf, tr = read_band(tif, band)
    except ValueError:
        return None
    mask = features.rasterize([(geom, 1)], out_shape=conf.shape, transform=tr).astype(bool)
    e = np.datetime64("1970-01-01", "D")
    lo = (np.datetime64(pd.Timestamp(start).date(), "D") - e).astype(int)
    hi = (np.datetime64(pd.Timestamp(end).date(), "D") - e).astype(int)
    return mask & np.isfinite(conf) & (conf > lo) & (conf <= hi)


def _px_ha() -> float:
    return config.params()["grid"]["resolution"] ** 2 / 1e4


def observed_ha(area, geom, asof, start=None) -> float | None:
    """Vahvistettu muutos (change.py) annetun alueen sisällä start-päivästä (oletus window_months) asof-päivään."""
    if start is None:
        start = pd.Timestamp(asof) - pd.DateOffset(months=config.params()["alerts"]["window_months"])
    m = confirmed(area, "vahvistus_pvm", geom, start, asof)
    return None if m is None else float(m.sum() * _px_ha())


def observed_range(area, union, asof, p, start=None) -> tuple[float | None, float | None, object]:
    """Havaitun muutoksen vaihteluväli (PLAN §11, Ylen luvut): yläraja = vahvistettu ilmoitusalueilla
    + observed_buffer_m; alaraja = vahvistettu ilmoitusalueiden sisällä (ei puskuria) JA puuton
    viimeisimmässä selkeässä kuvassa. Palauttaa (alaraja, yläraja, alarajan kuvapäivä)."""
    from rasterio import features

    from . import pysyvyys
    from .change import read_band

    if start is None:
        start = pd.Timestamp(asof) - pd.DateOffset(months=p["window_months"])
    hi = observed_ha(area, union.buffer(p["observed_buffer_m"]), asof, start)
    if hi is None:
        return None, None, None
    m = confirmed(area, "vahvistus_pvm", union, start, asof)
    conf, tr = read_band(area.out_dir / "muutos.tif", "vahvistus_pvm")
    forest, _ = read_band(area.out_dir / "muutos.tif", "metsa")
    inside = features.rasterize([(union.buffer(p["observed_buffer_m"]), 1)], out_shape=conf.shape,
                                transform=tr).astype(bool)
    reference = (forest > 0) & ~np.isfinite(conf) & ~inside
    got = pysyvyys.latest_treeless(area.name, m, reference, asof) if m.any() else None
    if got is None:
        return None, hi, None
    treeless, day = got
    return min(float(treeless.sum() * _px_ha()), hi), hi, day


def breakdown(area, union, asof, p, start=None) -> dict | None:
    """Ilmoitusalueiden erittely: yhtenäiset lohkot (yli l4_block_width_m leveät, vähintään l4_block_min_ha)
    ja muut (kapeat käytävät, pienet kuviot) sekä kunkin vahvistettu muutos ikkunan ajalta. Yksi luku
    sekoittaa muuten esimerkiksi tontin ja kilometrien johtokäytävän, joiden tekijä voi olla eri."""
    from rasterio import features
    from scipy import ndimage

    from .change import read_band

    tif = area.out_dir / "muutos.tif"
    if not tif.exists():
        return None
    conf, tr = read_band(tif, "vahvistus_pvm")
    ins = features.rasterize([(union, 1)], out_shape=conf.shape, transform=tr).astype(bool)
    res = config.params()["grid"]["resolution"]
    k = int(p["l4_block_width_m"] / res) + 1
    wide = ndimage.binary_dilation(ndimage.binary_opening(ins, structure=np.ones((k, k))), iterations=2) & ins
    lab, n = ndimage.label(wide)
    if start is None:
        start = pd.Timestamp(asof) - pd.DateOffset(months=p["window_months"])
    ch = confirmed(area, "vahvistus_pvm", union, start, asof)
    px = _px_ha()
    blocks, rest = [], ins.copy()
    for i in range(1, n + 1):
        m = lab == i
        if m.sum() * px < p["l4_block_min_ha"]:
            continue
        rest &= ~m
        blocks.append({"ilmoitettu_ha": round(float(m.sum() * px), 1), "havaittu_ha": round(float((ch & m).sum() * px), 1)})
    blocks.sort(key=lambda b: -b["ilmoitettu_ha"])
    return {"lohkot": blocks, "muut": {"ilmoitettu_ha": round(float(rest.sum() * px), 1),
                                       "havaittu_ha": round(float((ch & rest).sum() * px), 1)}}


def breakdown_text(bd: dict | None, lahde: str, p: dict) -> str:
    if not bd or not bd["lohkot"] or (bd["muut"]["ilmoitettu_ha"] < 5 and len(bd["lohkot"]) == 1):
        return ""
    key = "havaittu_ha" if lahde == "havaittu" else "ilmoitettu_ha"
    v = [f"{_fmt_ha(b[key])} ha" for b in bd["lohkot"]]
    n = len(v)
    luku = {1: "yhdellä", 2: "kahdella", 3: "kolmella", 4: "neljällä", 5: "viidellä"}.get(n, str(n))
    alat = v[0] if n == 1 else ", ".join(v[:-1]) + " ja " + v[-1]
    alku = "Ilmoitusalueiden sisällä raivattua on" if lahde == "havaittu" else "Ilmoitusalueista on"
    return (f" {alku} {luku} yhtenäisellä, yli {p['l4_block_width_m']} m leveällä lohkolla {alat} sekä kapeilla "
            f"käytävillä ja pienillä kuvioilla {_fmt_ha(bd['muut'][key])} ha. Avoin aineisto ei kerro ilmoittajaa, "
            f"joten eri osien tekijä ja tarkoitus (esimerkiksi tontti tai johto- tai tiekäytävä) on selvitettävä erikseen.")


def project_zone(area, decl, projects, p, asof=None):
    """Hankevyöhyke: maankäyttömuodon muutosta koskevat ilmoitusryhmät + puskuri ja rekisterin
    sijainti (ympyrä, jonka ala vastaa hankkeen pinta-alaa, + marginaali). Herkkä tunnistus
    (taso 2) on perusteltu vain täällä: muualla se hälyttäisi tavallisista avohakkuista."""
    from shapely.ops import unary_union

    parts = []
    # Vain riittävän suuret maankäyttömuodon muutokset: pienet (tontit, tiet) levittäisivät vyöhykkeen
    if asof is not None and len(decl):  # sama 24 kk ikkuna kuin tasolla 4
        decl = decl[decl.saapui >= pd.Timestamp(asof, tz="UTC") - pd.DateOffset(months=p["window_months"])]
    luc = decl[decl.apply(lambda r: _is_luc(r, p) and r.ha >= p["l1_luc_min_ha"], axis=1)] if len(decl) else decl
    if len(luc):
        parts.append(luc.union_all().buffer(p["zone_buffer_m"]))
    parts += register_sites(area, projects, p["zone_register_margin_m"], p["zone_register_min_radius_m"])
    if not parts:
        return None
    return unary_union(parts).intersection(box(*area.bbox))


def register_sites(area, projects, margin_m: float = 0, min_radius_m: float = 0) -> list:
    """Hankkeiden sijainnit datakeskusrekisteristä: ympyrä, jonka ala vastaa hankkeen pinta-alaa (+ marginaali)."""
    from pyproj import Transformer
    from shapely.geometry import Point

    tr = Transformer.from_crs(4326, area.crs, always_xy=True)
    out = []
    for pr in projects:
        if pr.get("lat") is None:
            continue
        x, y = tr.transform(pr["lon"], pr["lat"])
        r = np.sqrt((pr["pinta_ala_ha"] or 0) * 1e4 / np.pi)
        out.append(Point(x, y).buffer(max(r + margin_m, min_radius_m)))
    return out


def level2(area, decl, projects, p, asof) -> list[dict]:
    zone = project_zone(area, decl, projects, p, asof)
    if zone is None or zone.is_empty:
        return []
    start = pd.Timestamp(asof) - pd.Timedelta(days=p["l2_window_days"])
    m = confirmed(area, "herkka_vahvistus_pvm", zone, start, asof)
    if m is None:
        return []
    from .change import read_band

    conf, tr = read_band(area.out_dir / "muutos.tif", "herkka_vahvistus_pvm")
    out = []
    for cl in patch_clusters(m, tr, p["l2_min_ha"]):
        ha, geom = cl["ha"], cl["geom"]
        first = pd.Timestamp("1970-01-01") + pd.Timedelta(days=int(np.nanmin(conf[cl["mask"]])))
        explained = _explaining(decl, geom, first, p)
        on_site = any(site.intersects(geom) for site in register_sites(area, projects))
        out.append(_level2_alert(area, projects, p, ha, geom, first, explained, on_site))
    return out


def _explaining(decl, geom, first, p) -> gpd.GeoDataFrame | None:
    """Aiemmat ilmoitukset, jotka selittävät muutoksen: ne kattavat vähintään l2_explained_min_share
    muutoksesta, saapuivat ennen ensimmäistä vahvistusta ja olivat voimassa (3 v). Selittäviä ovat
    tavalliset hakkuut ja pienet, erilliset maankäyttömuodon muutokset (tontti, tie, maa-ainesalue).
    Hankkeen kokoinen maankäyttömuodon muutosten ryhmä (>= l2_explained_luc_max_ha) ei selitä,
    koska juuri sen toteutumista seurataan."""
    first = pd.Timestamp(first, tz="UTC")
    prior = decl[(decl.saapui <= first) & (decl.saapui >= first - pd.DateOffset(years=p["l2_explained_years"]))]
    prior = prior[prior.intersects(geom)]
    if prior.empty:
        return None
    luc_all = decl[decl.apply(lambda r: _is_luc(r, p), axis=1)]
    big = [g.union_all() for g in groups(luc_all, config.params()["cluster"]["buffer_m"])
           if g.union_all().area / 1e4 >= p["l2_explained_luc_max_ha"]]
    project_scale = prior.apply(lambda r: _is_luc(r, p) and any(b.intersects(r.geometry) for b in big), axis=1)
    if project_scale.any():
        return None
    explaining = prior[~project_scale]
    if explaining.union_all().intersection(geom).area / geom.area >= p["l2_explained_min_share"]:
        return explaining
    return None


def patch_clusters(mask: np.ndarray, transform, min_cluster_ha: float) -> list[dict]:
    """Muutospikselit -> laikut (>= cluster.min_area_ha, 8-naapurusto) -> ryhmät (cluster.buffer_m).
    Hajanainen kohina ei muodosta laikkuja, joten se ei kerry hälytykseksi (PLAN §4)."""
    from rasterio import features
    from scipy import ndimage
    from shapely.geometry import shape
    from shapely.ops import unary_union

    c = config.params()["cluster"]
    px = _px_ha()
    lab, n = ndimage.label(mask, structure=np.ones((3, 3)))
    if n == 0:
        return []
    sizes = ndimage.sum(mask, lab, index=np.arange(1, n + 1)) * px
    keep = np.isin(lab, np.flatnonzero(sizes >= c["min_area_ha"]) + 1)
    if not keep.any():
        return []
    r = max(1, int(round(c["buffer_m"] / 2 / config.params()["grid"]["resolution"])))
    grown = ndimage.binary_dilation(keep, structure=np.ones((3, 3)), iterations=r)
    glab, gn = ndimage.label(grown, structure=np.ones((3, 3)))
    out = []
    for k in range(1, gn + 1):
        m = keep & (glab == k)
        ha = float(m.sum() * px)
        if ha < min_cluster_ha:
            continue
        geom = unary_union([shape(g) for g, _ in features.shapes(m.astype(np.uint8), mask=m, transform=transform)])
        out.append({"ha": ha, "geom": geom, "mask": m})
    return out


def _level2_alert(area, projects, p, ha, geom, first, explained=None, on_site=False) -> dict:
    hanke = projects[0]["nimi"] if projects else area.name
    vaihe = f" Hankkeen vaihe datakeskusrekisterissä: {projects[0]['vaihe_teksti']}." if projects else ""
    selitys, todisteet = "", []
    if explained is not None:
        luc = explained.apply(lambda r: _is_luc(r, p), axis=1).any()
        laji = "pientä maankäyttömuodon muutosta koskeva" if luc else "tavallinen"
        selitys = (f" Muutoksen alueelle on jo aiemmin ({_fmt_d(explained.saapui.max())}) tehty {laji} "
                   f"metsänkäyttöilmoitus. Jos alue kuitenkin jää hankkeen vuoksi pysyvästi puuttomaksi, "
                   f"kyse on maankäyttömuodon muutoksesta. ")
        selitys += ("Muutos on hankkeen sijainnilla datakeskusrekisterin mukaan, joten prioriteetti on korkea."
                    if on_site else
                    "Kohdetta seurataan: prioriteetti nousee, jos alue jää paljaaksi tai sille rakennetaan.")
        todisteet = [{"lahde": "Suomen metsäkeskus, metsänkäyttöilmoitukset (CC BY 4.0)", "tunniste": n,
                      "url": METSAKESKUS_KARTTA, "kuvaus": f"aiempi ilmoitus {_fmt_ha(h)} ha, saapui {_fmt_d(s)}"}
                     for n, h, s in zip(explained.FORESTUSEDECLARATIONNUMBER, explained.ha, explained.saapui)]
    return {
        "id": f"{area.name}:2:{first.date()}",
        "alue": area.name, "taso": 2, "tyyppi": "ensimmaiset_merkit",
        "otsikko": f"Ensimmäisiä merkkejä metsänpeitteen muutoksesta: {_fmt_ha(ha)} ha ({hanke})",
        "kuvaus": (f"Satelliittiaikasarjassa näkyy hankkeen vyöhykkeellä yhtenäinen metsänpeitteen muutos noin "
                   f"{_fmt_ha(ha)} ha:n alalla {p['l2_window_days']} päivän aikana (ensimmäinen vahvistus "
                   f"{_fmt_d(first)}).{vaihe} Tunnistus on tavallista herkempi, joten kyse voi olla myös "
                   f"tavallisesta metsänhoidosta, myrskytuhosta tai väärästä hälytyksestä."),
        "jatkotoimi": ("Tarkista muutos uusimmasta Sentinel-2-kuvasta tai ortokuvasta. Jos kyse on raivauksesta, "
                       "selvitä, liittyykö se hankkeeseen ja onko hankkeen YVA kesken."),
        "tapahtuma_pvm": str(first.date()),
        "pinta_ala_ha": round(ha, 1), "pinta_alan_lahde": "havaittu",
        "korotukset": _escalations(projects, p) + (["hankkeen_sijainnilla"] if on_site else []),
        "prioriteetti": "seuranta" if explained is not None and not on_site else "korkea",
        "hanke": projects, "geometria": _wgs(geom.simplify(10), area.crs),
        "todisteet": [{"lahde": "Sentinel-2 ja Sentinel-1 (Copernicus), oma muutostunnistus",
                       "tunniste": "muutos.tif / herkka_vahvistus_pvm", "url": None,
                       "kuvaus": "herkkä vahvistus hankevyöhykkeellä, ks. menetelmä"}] + todisteet,
        "menetelma": (f"Taso 2: herkkä vahvistus (S2 z > {config.params()['change']['sensitive']['z_threshold']}, "
                      f"S1 z > {config.params()['change']['sensitive']['s1_z_threshold']}, pysyvyysehdot kuten "
                      f"tavallisesti) hankevyöhykkeellä (maankäyttömuodon muutosta koskevat ilmoitukset "
                      f">= {p['l1_luc_min_ha']} ha + {p['zone_buffer_m']} m ja datakeskusrekisterin sijainti). "
                      f"Laikut >= {config.params()['cluster']['min_area_ha']} ha ryhmitellään "
                      f"{config.params()['cluster']['buffer_m']} m:n etäisyydellä; ryhmä >= {p['l2_min_ha']} ha / "
                      f"{p['l2_window_days']} pv. Prioriteetti 'seuranta', jos aiemmat ilmoitukset ({p['l2_explained_years']} v; "
                      f"tavalliset hakkuut ja erilliset alle {p['l2_explained_luc_max_ha']} ha:n maankäyttömuodon "
                      f"muutokset) kattavat ≥ {p['l2_explained_min_share']:.0%} muutoksesta, muutos ei osu "
                      f"hankkeen kokoiseen maankäyttömuodon muutosten ryhmään eikä rekisterin mukaiselle "
                      f"hankkeen sijainnille."),
    }



def level_b(area, decl, projects, p, asof) -> list[dict]:
    """Taso B: hankevyöhykkeen vahvistettu muutos, joka on seuraavana kesänä yhä paljas tai jonka
    kasvillisuus ei palaa (pysyvyys.py). Tavallisena hakkuuna ilmoitettu alue, joka jää pysyvästi
    puuttomaksi, on maankäyttömuodon muutos."""
    from rasterio import features
    from shapely.geometry import shape
    from shapely.ops import unary_union

    from . import pysyvyys
    from .change import read_band

    zone = project_zone(area, decl, projects, p, asof)
    tif = area.out_dir / "muutos.tif"
    if zone is None or zone.is_empty or not tif.exists():
        return []
    e = pd.Timestamp("1970-01-01")
    asof_d = (pd.Timestamp(asof) - e).days
    first, tr = read_band(tif, "ensimmainen_pvm")
    conf, _ = read_band(tif, "vahvistus_pvm")
    sens, _ = read_band(tif, "herkka_vahvistus_pvm")
    with np.errstate(invalid="ignore"):
        day = np.where(conf <= asof_d, first, np.nan)
        day = np.where(np.isnan(day) & (sens <= asof_d), sens, day)
    in_zone = features.rasterize([(zone, 1)], out_shape=day.shape, transform=tr).astype(bool)
    day[~in_zone] = np.nan
    from scipy import ndimage

    lab, n = ndimage.label(np.isfinite(day), structure=np.ones((3, 3)))
    sizes = ndimage.sum(np.isfinite(day), lab, index=np.arange(1, n + 1)) * _px_ha()
    out = []
    for k in np.flatnonzero(sizes >= p["b"]["min_ha"]) + 1:
        m = lab == k
        r = pysyvyys.assess(area.name, m, day, asof)
        if r is None:
            continue
        m = r["maski"]
        geom = unary_union([shape(g) for g, _ in features.shapes(m.astype(np.uint8), mask=m, transform=tr)])
        explained = _explaining(decl, geom, r["alku"], p)
        on_site = any(site.intersects(geom) for site in register_sites(area, projects))
        out.append(_level_b_alert(area, projects, p, float(m.sum() * _px_ha()), geom, r, explained, on_site))
    return out


def _level_b_alert(area, projects, p, ha, geom, r, explained, on_site) -> dict:
    b = p["b"]
    start, season, bare_share = r["alku"], r["kesa"], r["paljas_osuus"]
    hanke = projects[0]["nimi"] if projects else area.name
    vaihe = f" Hankkeen vaihe datakeskusrekisterissä: {projects[0]['vaihe_teksti']}." if projects else ""
    if r["syy"] == "paljas":
        tila = "on paljasta maata, tietä tai rakennettua aluetta"
    else:
        tila = (f"ei ole vihertynyt kuten avohakkuut tavallisesti toisena kesänään (NDVI "
                f"{r['ndvi_edellinen']:.2f} → {r['ndvi']:.2f})").replace(".", ",")
    ilm, todisteet = "", []
    if explained is not None:
        luc = explained.apply(lambda r: _is_luc(r, p), axis=1).any()
        ilm = (f" Alueelle on tehty {'pientä maankäyttömuodon muutosta koskeva' if luc else 'tavallinen'} "
               f"metsänkäyttöilmoitus ({_fmt_d(explained.saapui.max())}). Jos alue jää pysyvästi puuttomaksi, "
               f"kyse on maankäyttömuodon muutoksesta.")
        todisteet = [{"lahde": "Suomen metsäkeskus, metsänkäyttöilmoitukset (CC BY 4.0)", "tunniste": n,
                      "url": METSAKESKUS_KARTTA, "kuvaus": f"aiempi ilmoitus {_fmt_ha(h)} ha, saapui {_fmt_d(s)}"}
                     for n, h, s in zip(explained.FORESTUSEDECLARATIONNUMBER, explained.ha, explained.saapui)]
    return {
        "id": f"{area.name}:B:{start.date()}",
        "alue": area.name, "taso": 5, "tyyppi": "pysyva_muutos",
        "otsikko": f"Taso B: muutos ei ole palautunut, {_fmt_ha(ha)} ha ({hanke})",
        "kuvaus": (f"Hankkeen vyöhykkeellä noin {_fmt_ha(ha)} ha:n alalla {_fmt_d(start)} alkanut metsänpeitteen "
                   f"muutos {tila} kesällä {season} (Sentinel-2, kesän mediaani; paljasta {bare_share:.0%}).{ilm}"
                   f"{vaihe} Hidas vihertyminen voi johtua myös karusta maasta tai maanmuokkauksesta."),
        "jatkotoimi": ("Tarkista alue uusimmasta ortokuvasta tai Sentinel-2-kuvasta: onko alueella maanrakennusta, "
                       "teitä tai rakennuksia? Selvitä, onko alueelle haettu rakentamislupaa tai tehty ilmoitus "
                       "valmistelevista toimenpiteistä kunnan rakennusvalvontaan, ja onko hankkeen YVA kesken."),
        "tapahtuma_pvm": f"{season}-08-31",
        "pinta_ala_ha": round(ha, 1), "pinta_alan_lahde": "havaittu",
        "korotukset": _escalations(projects, p) + (["hankkeen_sijainnilla"] if on_site else [])
                      + (["paljas_maa"] if r["syy"] == "paljas" else []),
        "prioriteetti": "korkea",
        "selittava_ilmoitus": (None if explained is None else
                               "luc" if explained.apply(lambda r: _is_luc(r, p), axis=1).any() else "tavallinen"),
        "hanke": projects, "geometria": _wgs(geom.simplify(10), area.crs),
        "todisteet": [{"lahde": "Sentinel-2 (Copernicus), oma muutostunnistus ja kesämediaani",
                       "tunniste": "muutos.tif + kesä " + str(season), "url": None,
                       "kuvaus": "ks. menetelmä"}] + todisteet,
        "menetelma": (f"Taso B: hankevyöhykkeen vahvistettu muutos; kesän (kk {config.params()['seasons']['summer']}) "
                      f"lumettomien havaintojen mediaani pikseleittäin. Paljas: NDVI < {b['bare_ndvi']} ja BSI > "
                      f"{b['bare_bsi']} vähintään {b['bare_share']:.0%} laikusta. Ei palautumista: toisena kesänä laikun "
                      f"NDVI-mediaani < {b['low_ndvi']} ja nousu edellisestä kesästä < {b['min_recovery']}. "
                      f"Yhtenäinen muutoslaikku ≥ {b['min_ha']} ha, arvioidaan pikselit, joiden NDVI oli muutosta "
                      f"edeltävänä kesänä ≥ {b['pre_ndvi']}."),
    }


def groups(gdf: gpd.GeoDataFrame, buffer_m: float) -> list[gpd.GeoDataFrame]:
    """Yhtenäiseksi katsottavat ryhmät: kuviot, joiden väli on alle buffer_m, kuuluvat samaan.
    (PLAN §4, §5: 300-500 m; käytetty sääntö kerrotaan hälytyksessä.)"""
    if gdf.empty:
        return []
    blobs = gpd.GeoSeries([gdf.buffer(buffer_m / 2).union_all()], crs=gdf.crs).explode(index_parts=False)
    out = []
    for blob in blobs:
        out.append(gdf[gdf.intersects(blob)])
    return out


def l4_window_months(projects: list[dict], p: dict) -> int:
    """Kertymän ikkuna. Hankealueella pidempi: osiin pilkottu raivaus (Pyhäjoki: 62 + 59 ha 10-12/2024,
    lisää 2026) ei saa pudota pois summasta pelkän ajan kulumisen vuoksi (PLAN §14)."""
    return p["l4_project_window_months"] if projects else p["window_months"]


def level4(area, decl, projects, p, asof) -> list[dict]:
    asof_ts = pd.Timestamp(asof, tz="UTC")
    months = l4_window_months(projects, p)
    win = decl[(decl.saapui >= asof_ts - pd.DateOffset(months=months))]
    luc = win[win.apply(lambda r: _is_luc(r, p), axis=1)] if len(win) else win
    buf = config.params()["cluster"]["buffer_m"]
    out = []
    for grp in groups(luc, buf):
        out += _level4_group(area, grp, projects, p, asof, buf, decl.crs, months)
    return out


def _level4_group(area, luc, projects, p, asof, buf, crs, months=None) -> list[dict]:
    months = months or p["window_months"]
    union = luc.union_all()
    decl_ha = union.area / 1e4  # yhdiste: päällekkäiset ilmoitukset eivät kerry kahdesti
    if decl_ha < 1:
        return []
    # Ryhmän pysyvä tunniste: varhaisin ryhmän ilmoitus
    anchor = luc.sort_values("saapui").FORESTUSEDECLARATIONNUMBER.iloc[0]
    # Havaittu muutos tavallisesta ikkunasta tai ryhmän varhaisimmasta ilmoituksesta, kumpi aiempi. Koko pitkää
    # ikkunaa ei käytetä: yläraja (+ puskuri) keräisi muuten vuosien tavallisia hakkuita ympäriltä.
    start = min(pd.Timestamp(asof) - pd.DateOffset(months=p["window_months"]),
                luc.saapui.min().tz_localize(None).normalize())
    lo, hi, lo_day = observed_range(area, union, asof, p, start)
    bd = breakdown(area, union, asof, p, start)

    out = []
    for lahde, ha in (("ilmoitettu", decl_ha), ("havaittu", hi)):
        if ha is None or ha < p["l4_approach_ha"]:
            continue
        # Havaitusta "ylittää" vain, jos varovainen alaraja ylittää; muuten "saattaa ylittää"
        ylittaa = (lo if lahde == "havaittu" else ha) is not None and (lo if lahde == "havaittu" else ha) >= p["l4_threshold_ha"]
        saattaa = lahde == "havaittu" and not ylittaa and ha >= p["l4_threshold_ha"]
        ala_txt = (f"{_fmt_ha(lo)}–{_fmt_ha(ha)}" if lahde == "havaittu" and lo is not None and lo < ha
                   else _fmt_ha(ha))
        if not (ylittaa or saattaa) and round(ha) >= p["l4_threshold_ha"]:  # 199,9 ha ei saa näkyä "200 ha"
            ala_txt = f"{ha:.1f}".replace(".", ",")
        hanke = projects[0]["nimi"] if projects else area.name
        vaihe = f" Hankkeen vaihe datakeskusrekisterissä: {projects[0]['vaihe_teksti']}." if projects else ""
        if lahde == "ilmoitettu":
            perus = (f"Hankkeen tarkastelualueelle on {months} kuukauden aikana tehty yhtenäisen alueen "
                     f"(kuviot alle {buf} m:n päässä toisistaan) metsänkäyttöilmoituksia, joissa hakkuun tarkoitus on "
                     f"maankäyttömuodon muutos, yhteensä noin {ala_txt} ha ({len(luc)} ilmoitusta, päällekkäisyydet "
                     f"poistettu). Ilmoitukset ovat aikomuksia.")
        else:
            perus = (f"Sentinel-2-aikasarjassa on havaittu ja vahvistettu metsänpeitteen muutos noin {ala_txt} ha:n "
                     f"alalla näiden maankäyttömuodon muutosta koskevien ilmoitusten alueella "
                     f"{_fmt_d(start)} jälkeen. Yläraja sisältää {p['observed_buffer_m']} m:n vyöhykkeen ilmoitusalueiden "
                     f"ympärillä; alaraja vain ilmoitusalueiden sisältä ne pikselit, jotka ovat puuttomia "
                     + (f"viimeisimmässä selkeässä kuvassa ({_fmt_d(lo_day)})." if lo_day is not None else
                        "viimeisimmässä selkeässä kuvassa (sellaista ei ollut, joten alaraja puuttuu).")
                     + " Pikselikoko on 10 m, joten reunoilla on epätarkkuutta.")
        out.append({
            # Erillinen tunniste lähestymiselle ja ylitykselle: kummankin ensimmäinen havaintopäivä säilyy
            "id": f"{area.name}:4:{lahde}:{anchor}:"
                  f"{p['l4_threshold_ha'] if ylittaa else str(p['l4_threshold_ha']) + 'm' if saattaa else p['l4_approach_ha']}",
            "alue": area.name, "taso": 4, "tyyppi": "yva_kynnys",
            "otsikko": (f"{'Ylittää' if ylittaa else 'Saattaa ylittää' if saattaa else 'Lähestyy'} 200 ha:n "
                        f"YVA-kynnyksen: {ala_txt} ha {lahde} ({hanke})"),
            "kuvaus": (f"{perus}{breakdown_text(bd, lahde, p)}{vaihe} YVA-lain (252/2017) liitteen 1 kohdan 2 f mukaan arviointimenettelyä "
                       f"sovelletaan, kun yli 200 ha:n yhtenäiseksi katsottavan alueen metsä-, suo- tai "
                       f"kosteikkoluonto muutetaan pysyväisluonteisesti. Yhtenäisyyden arvioi viranomainen."),
            "jatkotoimi": ("Selvitä hankkeen YVA-menettelyn vaihe ja onko viranomainen arvioinut toimenpiteet. "
                           "Mahdollinen yleisöilmoitus: Lupa- ja valvontavirasto."),
            "tapahtuma_pvm": str(pd.Timestamp(asof).date()) if lahde == "havaittu" else str(luc.saapui.max().date()),
            "pinta_ala_ha": round(float(ha), 1), "pinta_alan_lahde": lahde,
            "pinta_ala_vali_ha": ([round(lo, 1) if lo is not None else None, round(float(ha), 1)]
                                  if lahde == "havaittu" else None),
            "korotukset": _escalations(projects, p) + (["ylittaa_200ha"] if ylittaa else [])
                          + (["saattaa_ylittaa_200ha"] if saattaa else []),
            "erittely": bd,
            "prioriteetti": "korkea",
            "hanke": projects, "geometria": _wgs(union, crs),
            "todisteet": [{"lahde": "Suomen metsäkeskus, metsänkäyttöilmoitukset (CC BY 4.0)",
                           "tunniste": n, "url": METSAKESKUS_KARTTA, "kuvaus": f"{_fmt_ha(h)} ha, saapui {_fmt_d(s)}"}
                          for n, h, s in zip(luc.FORESTUSEDECLARATIONNUMBER, luc.ha, luc.saapui)]
                         + ([{"lahde": "Sentinel-2 (Copernicus), oma muutostunnistus", "tunniste": "muutos.tif",
                              "url": None, "kuvaus": "vahvistettu muutos, ks. menetelmä"}] if lahde == "havaittu" else []),
            "menetelma": (f"Taso 4: maankäyttömuodon muutosta koskevat ilmoitukset {months} kk ikkunassa "
                          f"(hankealueella {p['l4_project_window_months']} kk, muualla {p['window_months']} kk), "
                          f"ryhmitelty {buf} m:n etäisyydellä yhtenäisiksi alueiksi; pinta-ala geometrioiden yhdisteestä "
                          f"(ilmoitettu) tai vahvistettu muutos ryhmän alueella + {p['observed_buffer_m']} m (havaittu). "
                          f"Raja {p['l4_approach_ha']} / {p['l4_threshold_ha']} ha. Yhtenäisyyden tulkinta on alustava."),
        })
    return out


# ---------------------------------------------------------------- ajo

def _kind(a: dict) -> tuple:
    """Hälytysten vertailuavain: taso 4 -> (4, lähde, raja), taso 2 -> (2,), taso B -> (5,)."""
    if a["taso"] == 4:
        return 4, a["pinta_alan_lahde"], a["id"].split(":")[-1]
    return (a["taso"],)


def _stable_ids(new: list[dict], previous: list[dict]) -> list[dict]:
    """Alueet kasvavat ja yhdistyvät ajan myötä, jolloin ankkuri voi vaihtua. Tason 2 ja 4 hälytys
    tulkitaan samaksi kuin aiempi, jos tyyppi (ja tasolla 4 lähde ja raja) on sama ja alueet leikkaavat."""
    from shapely.geometry import shape

    gap = pd.Timedelta(days=config.params()["alerts"].get("same_alert_max_gap_days", 180))
    prev = [(a["id"], _kind(a), shape(a["geometria"]), pd.Timestamp(a["tapahtuma_pvm"]))
            for a in previous if a["taso"] in (2, 4, 5)]
    for a in new:
        if a["taso"] not in (2, 4, 5):
            continue
        k, g, t = _kind(a), shape(a["geometria"]), pd.Timestamp(a["tapahtuma_pvm"])
        for pid, pk, pg, pt in prev:
            # Taso 4 kertyy 24 kk ikkunassa, joten se on sama koko ikkunan ajan; taso 2 on "uusi muutos"
            if pk == k and pg.intersects(g) and (a["taso"] in (4, 5) or abs(t - pt) <= gap):
                a["id"] = pid
                break
    return new


def _kept_level4(new: list[dict], previous: list[dict]) -> list[dict]:
    """Kerran ylitetty YVA-kynnys ei katoa listalta, vaikka ilmoituksia putoaa ikkunasta tai aineistosta (PLAN §14):
    aiempi tason 4 ylitys tai mahdollinen ylitys säilytetään, ellei saman lähteen tason 4 hälytys kata samaa aluetta."""
    from shapely.geometry import shape

    ids = {a["id"] for a in new}
    cur = [(a["pinta_alan_lahde"], shape(a["geometria"])) for a in new if a["taso"] == 4]
    out = []
    for a in previous:
        if a["taso"] != 4 or a["id"] in ids or not {"ylittaa_200ha", "saattaa_ylittaa_200ha"} & set(a["korotukset"]):
            continue
        g = shape(a["geometria"])
        if not any(lahde == a["pinta_alan_lahde"] and cg.intersects(g) for lahde, cg in cur):
            out.append(a)
    return out


def _kept_alert(a: dict) -> dict:
    d = _fmt_d(a["viimeksi_voimassa"])
    return {**a, "kuvaus": a["kuvaus"] + (f" Hälytys on säilytetty: kynnys ylittyi viimeksi {d} tehdyssä ajossa, mutta "
                                          "osa ilmoituksista on sittemmin pudonnut tarkasteluikkunasta tai poistunut "
                                          "aineistosta. Aiemmin ylitetty kynnys on edelleen merkityksellinen tieto.")}


def run(area_name: str, asof: str | None = None) -> list[dict]:
    """asof = None: nykyhetki, tila tallennetaan. asof = 'YYYY-MM-DD': takautuva testi, joka käyttää
    vain silloin julkaistuksi oletettuja ilmoituksia (saapuminen + publish_lag_days) eikä tallenna tilaa."""
    area = config.area(area_name)
    p = config.params()["alerts"]
    projects = projects_for(area)
    decl = declarations(area)
    today = asof or str(date.today())
    perm = permits(area)
    if asof:
        known = decl.saapui + pd.Timedelta(days=p["publish_lag_days"])
        decl = decl[known <= pd.Timestamp(asof, tz="UTC")]
        perm = perm[perm.tunnettu <= pd.Timestamp(asof, tz="UTC")]
    l4 = level4(area, decl, projects, p, today)
    # Kun havaittu muutos on jo tasolla 4, "ensimmäiset merkit" eivät ole enää uutinen
    l2 = [] if any(a["pinta_alan_lahde"] == "havaittu" for a in l4) else level2(area, decl, projects, p, today)
    lb = level_b(area, decl, projects, p, today)
    # Seurattava vihje nousee, kun sama alue jää pysyväksi muutokseksi
    from shapely.geometry import shape

    for a in l2:
        if a["prioriteetti"] == "seuranta" and any(shape(a["geometria"]).intersects(shape(x["geometria"])) for x in lb):
            a["prioriteetti"] = "korkea"
            a["korotukset"] = a["korotukset"] + ["pysyva_muutos"]
    # Havaitun muutoksen yhteydessä kerrotaan, onko vyöhykkeellä rakentamislupia
    note = permit_note(perm, project_zone(area, decl, projects, p, today), p)
    for a in l2 + lb + [x for x in l4 if x["pinta_alan_lahde"] == "havaittu"]:
        a["kuvaus"] += note
    alerts = level1(area, decl, projects, p, today) + level1b(area, perm, decl, projects, p, today) + l2 + l4 + lb
    alerts.sort(key=lambda a: (a["prioriteetti"] == "seuranta", -a["taso"], a["tapahtuma_pvm"]))

    if asof is None:
        from . import lajit, state

        lajit.annotate(area, alerts, config.params()["lajit"])
        alerts += lajit.habitat_alerts(area, alerts, declarations_raw(area),
                                       project_zone(area, decl, projects, p, today), config.params()["lajit"])

        con = state.connect()
        previous = [json.loads(r[0]) for r in con.execute("SELECT payload FROM alerts WHERE area = ?", (area.name,))]
        alerts = [state.upsert(con, a) for a in _stable_ids(alerts, previous)]
        alerts += [_kept_alert(state.stored(con, a["id"])) for a in _kept_level4(alerts, previous)]
        alerts.sort(key=lambda a: (a["prioriteetti"] == "seuranta", -a["taso"], a["tapahtuma_pvm"]))
        (area.out_dir / "halytykset.json").write_text(json.dumps(alerts, ensure_ascii=False, indent=1))
    for a in alerts:
        kor = f"  [{', '.join(a['korotukset'])}]" if a["korotukset"] else ""
        prio = "  (seuranta)" if a["prioriteetti"] == "seuranta" else ""
        log.info("taso %d  %s  %s%s%s", a["taso"], a["tapahtuma_pvm"], a["otsikko"], kor, prio)
    return alerts


def backtest_steps(area_name: str, dates, first: dict | None = None) -> dict[str, tuple[str, dict]]:
    """Takautuvat ajot annettuina päivinä. first = {id: (ensimmäinen ajopäivä, hälytys)}; aiemmista
    askelista jatkettaessa annetaan niiden tulos (järjestys säilytettävä, _stable_ids nojaa siihen)."""
    first = dict(first or {})
    lg = logging.getLogger(__name__)
    level = lg.level
    lg.setLevel(logging.WARNING)
    try:
        for d in dates:
            for a in _stable_ids(run(area_name, asof=str(d.date())), [a for _, a in first.values()]):
                first.setdefault(a["id"], (str(d.date()), a))
    finally:
        lg.setLevel(level)
    return first


def backtest_frame(first: dict[str, tuple[str, dict]]) -> pd.DataFrame:
    rows = [{"ensimmainen_ajo": d, "taso": a["taso"], "tapahtuma": a["tapahtuma_pvm"], "otsikko": a["otsikko"],
             "korotukset": ",".join(a["korotukset"]), "prioriteetti": a["prioriteetti"], "tyyppi": a["tyyppi"],
             "lahde": a["pinta_alan_lahde"]} for d, a in first.values()]
    return pd.DataFrame(rows).sort_values(["ensimmainen_ajo", "taso"]) if rows else pd.DataFrame()


def backtest(area_name: str, start: str, end: str, step_days: int = 7) -> pd.DataFrame:
    """Milloin kukin hälytys olisi syntynyt ensimmäisen kerran, jos työkalu olisi ajettu viikoittain."""
    return backtest_frame(backtest_steps(area_name, pd.date_range(start, end, freq=f"{step_days}D")))

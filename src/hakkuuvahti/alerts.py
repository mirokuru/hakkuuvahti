"""Hälytystasot 1 (paperisignaali) ja 4 (YVA-kynnys lähestyy) (PLAN §11).

Hälytys on vihje tutkia asiaa, ei väite laittomuudesta. Tekstit pidetään neutraaleina.
Hälytyksen tietomalli (JSON) on sopimus käyttöliittymälle; kentät:
  id, alue, taso, tyyppi, otsikko, kuvaus, jatkotoimi, tapahtuma_pvm, pinta_ala_ha,
  pinta_alan_lahde (ilmoitettu|havaittu), korotukset[], hanke{}, todisteet[], geometria (GeoJSON, WGS84),
  menetelma, sekä tilasta: tyokalu_nki_ensin, tila, huomio"""
from __future__ import annotations

import json
import logging
from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box, mapping

from . import config

log = logging.getLogger(__name__)

PURPOSE = {1: "kasvatushakkuu", 2: "uudistushakkuu", 3: "erikoishakkuu", 4: "erikoishakkuu",
           5: "maankäyttömuodon muutos", 6: "metsätuhoalue"}  # koodisto 18.11.2020; 3-4 tarkistettava
PHASE = {"esiselvitys": "esiselvitys", "kaavoitus": "kaavoitus", "yva_vireilla": "YVA vireillä",
         "yva_paattynyt": "YVA päättynyt", "lupamenettely": "lupamenettely", "rakenteilla": "rakenteilla",
         "toiminnassa": "toiminnassa", "peruttu": "peruttu"}
METSAKESKUS_KARTTA = "https://www.metsaan.fi/karttapalvelu"  # Metsäkeskuksen avoin karttapalvelu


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
             "rekisteri_url": r.rekisteri_url} for r in h.itertuples()]


def declarations(area: config.Area) -> gpd.GeoDataFrame:
    """Ilmoitukset ilmoitusnumeroittain: kuviot yhdistetty, pinta-alat summattu."""
    d = gpd.read_file(area.cache_dir / "ref.gpkg", layer="metsankayttoilmoitukset")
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
    if any(pr["vaihe"] in p["yva_open_phases"] for pr in projects):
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
            "otsikko": f"Metsänkäyttöilmoitus {_fmt_ha(r.ha)} ha hankealueelle ({hanke})",
            "kuvaus": (f"Metsäkeskukseen on {_fmt_d(r.saapui)} saapunut metsänkäyttöilmoitus "
                       f"{_fmt_ha(r.ha)} ha:n alueelle hankkeen tarkastelualueella. Hakkuun tarkoitus: {tarkoitus}."
                       f"{vaihe} Ilmoitus on hakkuuaikomus, eikä se kerro, onko hakkuu toteutunut tai "
                       f"onko toimenpiteelle tarvittavat luvat."),
            "jatkotoimi": ("Selvitä, liittyykö ilmoitus hankkeeseen ja onko hankkeen ympäristövaikutusten "
                           "arviointi kesken. Tarvittaessa kysy kunnalta tai Lupa- ja valvontavirastolta."),
            "tapahtuma_pvm": str(r.saapui.date()),
            "pinta_ala_ha": round(float(r.ha), 1), "pinta_alan_lahde": "ilmoitettu",
            "korotukset": kor + (["maankayttomuodon_muutos"] if luc else []),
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


def observed_ha(area, geom, asof) -> float | None:
    """Vahvistettu muutos (change.py) annetun alueen sisällä asof-päivään mennessä."""
    tif = area.out_dir / "muutos.tif"
    if not tif.exists():
        return None
    import rasterio
    from rasterio import features

    with rasterio.open(tif) as src:
        conf = src.read(2)  # vahvistus_pvm, päiviä 1970-01-01
        mask = features.rasterize([(geom, 1)], out_shape=conf.shape, transform=src.transform).astype(bool)
        px = abs(src.transform.a * src.transform.e) / 1e4
    lim = (np.datetime64(asof, "D") - np.datetime64("1970-01-01", "D")).astype(int)
    start = lim - 30 * config.params()["alerts"]["window_months"]
    ok = mask & np.isfinite(conf) & (conf <= lim) & (conf >= start)
    return float(ok.sum() * px)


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


def level4(area, decl, projects, p, asof) -> list[dict]:
    asof_ts = pd.Timestamp(asof, tz="UTC")
    win = decl[(decl.saapui >= asof_ts - pd.DateOffset(months=p["window_months"]))]
    luc = win[win.apply(lambda r: _is_luc(r, p), axis=1)] if len(win) else win
    buf = config.params()["cluster"]["buffer_m"]
    out = []
    for grp in groups(luc, buf):
        out += _level4_group(area, grp, projects, p, asof, buf, decl.crs)
    return out


def _level4_group(area, luc, projects, p, asof, buf, crs) -> list[dict]:
    union = luc.union_all()
    decl_ha = union.area / 1e4  # yhdiste: päällekkäiset ilmoitukset eivät kerry kahdesti
    if decl_ha < 1:
        return []
    # Ryhmän pysyvä tunniste: varhaisin ryhmän ilmoitus
    anchor = luc.sort_values("saapui").FORESTUSEDECLARATIONNUMBER.iloc[0]
    obs = observed_ha(area, union.buffer(p["observed_buffer_m"]), asof)

    out = []
    for lahde, ha in (("ilmoitettu", decl_ha), ("havaittu", obs)):
        if ha is None or ha < p["l4_approach_ha"]:
            continue
        ylittaa = ha >= p["l4_threshold_ha"]
        hanke = projects[0]["nimi"] if projects else area.name
        vaihe = f" Hankkeen vaihe datakeskusrekisterissä: {projects[0]['vaihe_teksti']}." if projects else ""
        if lahde == "ilmoitettu":
            perus = (f"Hankkeen tarkastelualueelle on {p['window_months']} kuukauden aikana tehty yhtenäisen alueen "
                     f"(kuviot alle {buf} m:n päässä toisistaan) metsänkäyttöilmoituksia, joissa hakkuun tarkoitus on "
                     f"maankäyttömuodon muutos, yhteensä noin {_fmt_ha(ha)} ha ({len(luc)} ilmoitusta, päällekkäisyydet "
                     f"poistettu). Ilmoitukset ovat aikomuksia.")
        else:
            perus = (f"Sentinel-2-aikasarjassa on havaittu ja vahvistettu metsänpeitteen muutos noin {_fmt_ha(ha)} ha:n "
                     f"alalla näiden maankäyttömuodon muutosta koskevien ilmoitusten alueella (+{p['observed_buffer_m']} m) "
                     f"{p['window_months']} kuukauden aikana.")
        out.append({
            # Erillinen tunniste lähestymiselle ja ylitykselle: kummankin ensimmäinen havaintopäivä säilyy
            "id": f"{area.name}:4:{lahde}:{anchor}:{p['l4_threshold_ha'] if ylittaa else p['l4_approach_ha']}",
            "alue": area.name, "taso": 4, "tyyppi": "yva_kynnys",
            "otsikko": (f"{'Ylittää' if ylittaa else 'Lähestyy'} 200 ha:n YVA-kynnyksen: "
                        f"{_fmt_ha(ha)} ha {lahde} ({hanke})"),
            "kuvaus": (f"{perus}{vaihe} YVA-lain (252/2017) liitteen 1 kohdan 2 f mukaan arviointimenettelyä "
                       f"sovelletaan, kun yli 200 ha:n yhtenäiseksi katsottavan alueen metsä-, suo- tai "
                       f"kosteikkoluonto muutetaan pysyväisluonteisesti. Yhtenäisyyden arvioi viranomainen."),
            "jatkotoimi": ("Selvitä hankkeen YVA-menettelyn vaihe ja onko viranomainen arvioinut toimenpiteet. "
                           "Mahdollinen yleisöilmoitus: Lupa- ja valvontavirasto."),
            "tapahtuma_pvm": str(pd.Timestamp(asof).date()) if lahde == "havaittu" else str(luc.saapui.max().date()),
            "pinta_ala_ha": round(float(ha), 1), "pinta_alan_lahde": lahde,
            "korotukset": _escalations(projects, p) + (["ylittaa_200ha"] if ylittaa else []),
            "hanke": projects, "geometria": _wgs(union, crs),
            "todisteet": [{"lahde": "Suomen metsäkeskus, metsänkäyttöilmoitukset (CC BY 4.0)",
                           "tunniste": n, "url": METSAKESKUS_KARTTA, "kuvaus": f"{_fmt_ha(h)} ha, saapui {_fmt_d(s)}"}
                          for n, h, s in zip(luc.FORESTUSEDECLARATIONNUMBER, luc.ha, luc.saapui)]
                         + ([{"lahde": "Sentinel-2 (Copernicus), oma muutostunnistus", "tunniste": "muutos.tif",
                              "url": None, "kuvaus": "vahvistettu muutos, ks. menetelmä"}] if lahde == "havaittu" else []),
            "menetelma": (f"Taso 4: maankäyttömuodon muutosta koskevat ilmoitukset {p['window_months']} kk ikkunassa, "
                          f"ryhmitelty {buf} m:n etäisyydellä yhtenäisiksi alueiksi; pinta-ala geometrioiden yhdisteestä "
                          f"(ilmoitettu) tai vahvistettu muutos ryhmän alueella + {p['observed_buffer_m']} m (havaittu). "
                          f"Raja {p['l4_approach_ha']} / {p['l4_threshold_ha']} ha. Yhtenäisyyden tulkinta on alustava."),
        })
    return out


# ---------------------------------------------------------------- ajo

def _kind(alert_id: str) -> tuple[str, str]:
    """'alue:4:lahde:ankkuri:raja' -> (lahde, raja)"""
    parts = alert_id.split(":")
    return parts[2], parts[-1]


def _stable_ids(new: list[dict], previous: list[dict]) -> list[dict]:
    """Ryhmä kasvaa ja yhdistyy ajan myötä, jolloin sen ankkuri voi vaihtua. Tason 4 hälytys
    tulkitaan samaksi kuin aiempi, jos lähde ja raja ovat samat ja alueet leikkaavat."""
    from shapely.geometry import shape

    prev = [(a["id"], shape(a["geometria"])) for a in previous if a["taso"] == 4]
    for a in new:
        if a["taso"] != 4:
            continue
        kind = _kind(a["id"])
        g = shape(a["geometria"])
        for pid, pg in prev:
            if _kind(pid) == kind and pg.intersects(g):
                a["id"] = pid
                break
    return new



def run(area_name: str, asof: str | None = None) -> list[dict]:
    """asof = None: nykyhetki, tila tallennetaan. asof = 'YYYY-MM-DD': takautuva testi, joka käyttää
    vain silloin julkaistuksi oletettuja ilmoituksia (saapuminen + publish_lag_days) eikä tallenna tilaa."""
    area = config.area(area_name)
    p = config.params()["alerts"]
    projects = projects_for(area)
    decl = declarations(area)
    today = asof or str(date.today())
    if asof:
        known = decl.saapui + pd.Timedelta(days=p["publish_lag_days"])
        decl = decl[known <= pd.Timestamp(asof, tz="UTC")]
    alerts = level1(area, decl, projects, p, today) + level4(area, decl, projects, p, today)
    alerts.sort(key=lambda a: (-a["taso"], a["tapahtuma_pvm"]))

    if asof is None:
        from . import state

        con = state.connect()
        previous = [json.loads(r[0]) for r in con.execute("SELECT payload FROM alerts WHERE area = ?", (area.name,))]
        alerts = [state.upsert(con, a) for a in _stable_ids(alerts, previous)]
        (area.out_dir / "halytykset.json").write_text(json.dumps(alerts, ensure_ascii=False, indent=1))
    for a in alerts:
        kor = f"  [{', '.join(a['korotukset'])}]" if a["korotukset"] else ""
        log.info("taso %d  %s  %s%s", a["taso"], a["tapahtuma_pvm"], a["otsikko"], kor)
    return alerts


def backtest(area_name: str, start: str, end: str, step_days: int = 7) -> pd.DataFrame:
    """Milloin kukin hälytys olisi syntynyt ensimmäisen kerran, jos työkalu olisi ajettu viikoittain."""
    first: dict[str, tuple[str, dict]] = {}
    lg = logging.getLogger(__name__)
    level = lg.level
    lg.setLevel(logging.WARNING)
    try:
        for d in pd.date_range(start, end, freq=f"{step_days}D"):
            for a in _stable_ids(run(area_name, asof=str(d.date())), [a for _, a in first.values()]):
                first.setdefault(a["id"], (str(d.date()), a))
    finally:
        lg.setLevel(level)
    rows = [{"ensimmainen_ajo": d, "taso": a["taso"], "tapahtuma": a["tapahtuma_pvm"], "otsikko": a["otsikko"],
             "korotukset": ",".join(a["korotukset"])} for d, a in first.values()]
    return pd.DataFrame(rows).sort_values(["ensimmainen_ajo", "taso"]) if rows else pd.DataFrame()

"""Lajihavainnot (laji.fi) ja luontoarvosignaali (PLAN §14).

Haku: laji.fi:n julkinen tietovarasto (warehouse/query/unit/list), ei viranomaisrajapintaa. Mukaan otetaan lajit,
joilla on suojelun kannalta merkittävä hallinnollinen asema (VIRVA-rajauksen listat, Luontokartoittaja) tai jotka
ovat uhanalaisia (CR/EN/VU), havainnot vuodesta 2010 ja sijainnin tarkkuus enintään 100 m. Karkeistetut
sensitiivisten lajien havainnot jäävät tarkkuusrajan vuoksi pois, joten havainnon puuttuminen ei kerro mitään.

Esilaskenta: alerts.run liittää hälytyksiin havainnot, jotka ovat enintään `lajit.distance_m` päässä hälytyksen
alueesta (ilmoitus tai havaittu muutos), sekä metsänkäyttöilmoitusten kuviot, joille on kirjattu metsälain 10 §:n
erityisen tärkeä elinympäristö tai muu luontokohde (config/mki_koodisto.yaml). Havaintojen koordinaatteja ei viedä sivulle, vain laji, päivä ja etäisyys."""
from __future__ import annotations

import logging
import os

import geopandas as gpd
import pandas as pd
import requests

from . import config

log = logging.getLogger(__name__)
WAREHOUSE = "https://api.laji.fi/warehouse/query/unit/list"
LAJI_URL = "https://laji.fi/observation/list"
PAGE = 500
LAYER = "lajihavainnot"

ANNEX_IV = "MX.habitatsDirectiveAnnexIV"
SPECIAL = "MX.finlex160_1997_appendix4_specialInterest_2021"
# VIRVA-rajauksen hallinnolliset listat (Luontokartoittaja, speciesObservationsData.js)
ADMIN = [
    "MX.finlex160_1997_appendix4_2021", SPECIAL, "MX.finlex160_1997_appendix2a", "MX.finlex160_1997_appendix2b",
    "MX.finlex160_1997_appendix3a", "MX.finlex160_1997_appendix3b", "MX.finlex160_1997_appendix3c",
    "MX.finlex160_1997_largeBirdsOfPrey", "MX.habitatsDirectiveAnnexII", ANNEX_IV,
    "MX.birdsDirectiveStatusAppendix1",
]
THREATENED = ["CR", "EN", "VU"]
SELECTED = ",".join([
    "unit.unitId", "unit.linkings.taxon.id", "unit.linkings.taxon.vernacularName",
    "unit.linkings.taxon.scientificName", "unit.linkings.taxon.latestRedListStatusFinland",
    "unit.linkings.taxon.administrativeStatuses", "unit.linkings.taxon.sensitive",
    "gathering.eventDate.begin", "gathering.interpretations.coordinateAccuracy",
    "gathering.conversions.eurefCenterPoint", "document.collectionId", "document.licenseId",
])
COLUMNS = ["tunniste", "taksoni", "laji", "tieteellinen", "pvm", "tarkkuus_m", "uhanalaisuus", "liite_iv",
           "erityisesti_suojeltava", "sensitiivinen", "aineisto", "lisenssi"]


def _tail(uri: str | None) -> str | None:
    return uri.rsplit("/", 1)[-1] if uri else None


def _row(r: dict) -> dict:
    u, g, d = r["unit"], r.get("gathering", {}), r.get("document", {})
    t = u.get("linkings", {}).get("taxon", {})
    adm = {_tail(s) for s in t.get("administrativeStatuses", [])}
    pt = g.get("conversions", {}).get("eurefCenterPoint", {})
    return {
        "tunniste": u["unitId"], "taksoni": _tail(t.get("id")),
        "laji": t.get("vernacularName", {}).get("fi") or t.get("scientificName"),
        "tieteellinen": t.get("scientificName"),
        "pvm": g.get("eventDate", {}).get("begin"),
        "tarkkuus_m": g.get("interpretations", {}).get("coordinateAccuracy"),
        "uhanalaisuus": (_tail(t.get("latestRedListStatusFinland", {}).get("status")) or "").removeprefix("MX.iucn") or None,
        "liite_iv": ANNEX_IV in adm, "erityisesti_suojeltava": SPECIAL in adm,
        "sensitiivinen": bool(t.get("sensitive")),
        "aineisto": d.get("collectionId"), "lisenssi": _tail(d.get("licenseId")),
        "x": pt.get("lon"), "y": pt.get("lat"),
    }


def _get(params: dict, headers: dict, tries: int = 3) -> dict:
    """Tietovarasto on kaupunkialueilla (Espoo) toisinaan hidas: aikakatkaisu yritetään uudelleen."""
    import time

    for i in range(tries):
        try:
            r = requests.get(WAREHOUSE, params=params, headers=headers, timeout=180)
            r.raise_for_status()
            return r.json()
        except (requests.Timeout, requests.ConnectionError) as e:
            if i == tries - 1:
                raise
            log.warning("laji.fi: %s, yritetään uudelleen", type(e).__name__)
            time.sleep(10 * (i + 1))


def _query(bbox: tuple, token: str, **filters) -> list[dict]:
    params = {"coordinates": f"{bbox[1]:.0f}:{bbox[3]:.0f}:{bbox[0]:.0f}:{bbox[2]:.0f}:EUREF:1",
              "coordinateAccuracyMax": 100, "time": "2010-01-01/",
              "recordQuality": "EXPERT_VERIFIED,COMMUNITY_VERIFIED,NEUTRAL",
              "selected": SELECTED, "pageSize": PAGE, **filters}
    headers = {"Authorization": f"Bearer {token}", "API-Version": "1"}
    rows, page = [], 1
    while page:
        d = _get({**params, "page": page}, headers)
        rows += [_row(x) for x in d.get("results", [])]
        page = d.get("nextPage")
    return rows


def fetch(bbox: tuple, crs: str) -> gpd.GeoDataFrame:
    """bbox = ETRS-TM35FIN (EPSG:3067). Hallinnollinen asema TAI uhanalaisuus (taxonAdminFiltersOperator=OR)."""
    config.load_secrets()
    token = os.environ.get("LAJI_API_TOKEN")
    if not token:
        raise RuntimeError("LAJI_API_TOKEN puuttuu (ks. config.load_secrets)")
    rows = _query(bbox, token, administrativeStatusId=",".join(ADMIN), taxonAdminFiltersOperator="OR",
                  redListStatusId=",".join(f"MX.iucn{c}" for c in THREATENED))
    if not rows:
        return gpd.GeoDataFrame({c: [] for c in COLUMNS}, geometry=[], crs=crs)
    df = pd.DataFrame(rows).drop_duplicates("tunniste").dropna(subset=["x", "y"])
    g = gpd.GeoDataFrame(df.drop(columns=["x", "y"]), geometry=gpd.points_from_xy(df.x, df.y), crs=3067)
    return g.to_crs(crs)


def observations(area: config.Area) -> gpd.GeoDataFrame | None:
    """Välimuistin havainnot; None, jos lajihavaintoja ei ole haettu alueelle."""
    import pyogrio

    path = area.cache_dir / "ref.gpkg"
    if not path.exists() or LAYER not in pyogrio.list_layers(path)[:, 0]:
        return None
    return gpd.read_file(path, layer=LAYER)


def _fmt_dist(m: float) -> str:
    # Havainnon sijainnin tarkkuus on enintään 100 m, joten aivan reunan lähellä oleva lasketaan alueelle
    return "alueella tai sen reunalla" if m < 10 else f"{m:.0f} m päässä"


def _summary(obs: pd.DataFrame) -> list[dict]:
    """Lajeittain: havaintojen määrä, viimeisin päivä ja lyhin etäisyys."""
    out = []
    for (laji, taksoni), g in obs.groupby(["laji", "taksoni"]):
        out.append({"laji": laji, "tieteellinen": g.tieteellinen.iloc[0], "taksoni": taksoni,
                    "havaintoja": len(g), "viimeisin": max(g.pvm.dropna(), default=None),
                    "etaisyys_m": round(float(g.etaisyys.min())), "liite_iv": bool(g.liite_iv.any()),
                    "erityisesti_suojeltava": bool(g.erityisesti_suojeltava.any()),
                    "uhanalaisuus": g.uhanalaisuus.dropna().iloc[0] if g.uhanalaisuus.notna().any() else None,
                    "url": f"{LAJI_URL}?taxonId={taksoni}"})
    return sorted(out, key=lambda s: (not s["liite_iv"], not s["erityisesti_suojeltava"], s["etaisyys_m"]))


def _text(lajit: list[dict], habitats: list[dict], dist: float) -> str:
    from .alerts import _fmt_d, _fmt_ha

    parts = []
    if lajit:
        def one(s):
            tag = ("luontodirektiivin liite IV" if s["liite_iv"] else "erityisesti suojeltava" if s["erityisesti_suojeltava"]
                   else f"uhanalaisuus {s['uhanalaisuus']}" if s["uhanalaisuus"] in THREATENED else "suojelullinen asema")
            return f"{s['laji']} ({tag}; {_fmt_dist(s['etaisyys_m'])}, viimeksi {_fmt_d(s['viimeisin']) if s['viimeisin'] else 'ei päivää'})"
        parts.append(f" Alueelta tai enintään {dist:.0f} m:n päästä on laji.fi:ssä havaintoja suojelun kannalta "
                     f"merkittävistä lajeista: {'; '.join(one(s) for s in lajit)}.")
        if any(s["liite_iv"] for s in lajit):
            parts.append(" Luontodirektiivin liitteen IV lajien lisääntymis- ja levähdyspaikkojen hävittäminen ja "
                         "heikentäminen on kielletty (LsL 78 §) pinta-alasta riippumatta. Havainto ei yksin osoita "
                         "lisääntymis- tai levähdyspaikkaa.")
    if habitats:
        def kohde(h):
            nimi = h["elinymparisto"] or h["luontokohde"]
            lisa = (["metsälain 10 §:n erityisen tärkeä elinympäristö"] if h["metsalaki_10"] else []) + (
                [f"lisäksi {_lc(h['luontokohde'])}"] if h["elinymparisto"] and h["luontokohde"] else [])
            return f"{nimi} ({'; '.join(lisa + [f'{_source(h)}, kuvio {_fmt_ha(h['ha'])} ha'])})"
        parts.append(" Hälytyksen alueella on metsänkäyttöilmoituksiin kirjattuja tai Metsäkeskuksen rekisterin "
                     f"luontokohteita: {'; '.join(kohde(h) for h in habitats)}. Kirjaus tarkoittaa, että ilmoittaja tai "
                     "Metsäkeskus on tunnistanut kohteen.")
        parts += [_preserved_text(h) for h in habitats]
        if any(h["vesilaki"] for h in habitats):
            parts.append(" Luonnontilaisen noron, lähteen (ei Lapin maakunnassa) ja enintään hehtaarin lammen "
                         "(ei Lapin maakunnassa) luonnontilan vaarantaminen on kielletty (vesilaki 2 luku 11 §).")
    return "".join(parts)


# Tarkenteet, joihin vesilain 2:11 § voi soveltua: lampi, lähde, lähteikkö, noro, tihkupinta
VESILAKI = {613, 614, 615, 623, 624}
# Muut luontokohteet, jotka nostavat hälytystä: Natura 2000, liito-oravan esiintymisalue
KOROTTAVAT = {22, 640}


def _code(v) -> int:
    v = pd.to_numeric(v, errors="coerce")
    return 0 if pd.isna(v) else int(v)


def _lc(name: str) -> str:
    """Koodiston nimi lauseen keskelle: alkukirjain pieneksi, paitsi erisnimissä (Natura 2000)."""
    return name if name.startswith("Natura") else name[:1].lower() + name[1:]


def _overlaps(kuvio, geom) -> bool:
    """Kuvio kuuluu hälytykseen, kun vähintään 10 % siitä on hälytyksen alueella (pelkkä reunan kosketus ei riitä)."""
    return kuvio.intersection(geom).area > 0.1 * kuvio.area


def habitats(decl: gpd.GeoDataFrame) -> list[dict]:
    """Ilmoituskuviot, joille on kirjattu metsälain 10 §:n erityisen tärkeä elinympäristö (HABITATCODE) tai muu
    luontokohde (OTHERHABITATCODE). Nimet Metsäkeskuksen koodistosta (config/mki_koodisto.yaml)."""
    k = config._yaml("mki_koodisto.yaml")
    out = []
    for r in decl.itertuples():
        h, d, o = (_code(getattr(r, c, None)) for c in ("HABITATCODE", "DETAILEDHABITATCODE", "OTHERHABITATCODE"))
        if not h and not o:
            continue
        op = _code(getattr(r, "HABITATOPERATION", None))
        cut = _code(getattr(r, "CUTTINGREALIZATIONPRACTICE", None))
        out.append({"ilmoitus": str(r.FORESTUSEDECLARATIONNUMBER), "ha": float(r.AREA or 0), "geometry": r.geometry,
                    "saapui": str(pd.Timestamp(r.DECLARATIONARRIVALDATE).date()) if getattr(r, "DECLARATIONARRIVALDATE", None) else None,
                    "elinymparisto": ((d and k["detailedhabitatcode"].get(d)) or k["habitatcode"].get(h)) if h else None,
                    "metsalaki_10": bool(h), "luontokohde": k["otherhabitatcode"].get(o) if o else None,
                    "toimenpide": k["habitatoperation"].get(op) if op else None,
                    "hakkuutapa": k["cuttingrealizationpractice"].get(cut) if cut else None,
                    "vesilaki": d in VESILAKI or o in VESILAKI, "korottava": o in KOROTTAVAT})
    return out


REKISTERI = "metsalaki_kohteet"  # fetch_ref.REKISTERI


def registry(area: config.Area, decl: gpd.GeoDataFrame) -> list[dict]:
    """Metsäkeskuksen rekisterin metsälain 10 §:n kohteet (habitat-WFS) samassa muodossa kuin ilmoituskuviot.
    Tyyppi on SPECIALFEATURECODE (uudessa tietomallissa HABITATCODE), sama koodisto kuin ilmoitusten
    DETAILEDHABITATCODE. Kohteelle liitetään sen alueelle (≥ 10 %) tehdyt metsänkäyttöilmoitukset ja suurimman
    päällekkäisen ilmoituskuvion hakkuutapa; `saapui` on varhaisimman tällaisen ilmoituksen saapumispäivä."""
    import pyogrio

    path = getattr(area, "cache_dir", None) and area.cache_dir / "ref.gpkg"
    if not path or not path.exists() or REKISTERI not in pyogrio.list_layers(path)[:, 0]:
        return []
    g = gpd.read_file(path, layer=REKISTERI)
    k = config._yaml("mki_koodisto.yaml")
    out = []
    for r in g.itertuples():
        c = _code(getattr(r, "HABITATCODE", None) or getattr(r, "SPECIALFEATURECODE", None))
        geom = r.geometry
        if geom is None or geom.is_empty:
            continue
        cover = decl[decl.intersects(geom)] if len(decl) else decl
        cover = cover.assign(osuus=cover.intersection(geom).area / geom.area) if len(cover) else cover
        cover = cover[cover.osuus > 0.1].sort_values("osuus", ascending=False) if len(cover) else cover
        cut = _code(cover.iloc[0].get("CUTTINGREALIZATIONPRACTICE")) if len(cover) else 0
        saapui = pd.to_datetime(cover["DECLARATIONARRIVALDATE"]).min() if len(cover) else None
        out.append({"ilmoitus": None, "rekisteri": True, "tunniste": str(r.id).removeprefix("habitat."),
                    "ha": float(r.AREA or geom.area / 1e4), "geometry": geom,
                    "saapui": str(saapui.date()) if saapui is not None and pd.notna(saapui) else None,
                    "elinymparisto": k["detailedhabitatcode"].get(c, f"elinympäristökoodi {c}"),
                    "metsalaki_10": True, "luontokohde": None, "toimenpide": None,
                    "hakkuutapa": k["cuttingrealizationpractice"].get(cut) if cut else None,
                    "ilmoitukset": sorted({str(x) for x in cover["FORESTUSEDECLARATIONNUMBER"]}) if len(cover) else [],
                    # Ilmoitus rajautuu kohteeseen: kohde on usein rajattu hakkuukuvion ulkopuolelle
                    "viereiset_ilmoitukset": sorted({str(x) for x in decl[decl.distance(geom) <= 20]
                                                     ["FORESTUSEDECLARATIONNUMBER"]} - {str(x) for x in (
                                                     cover["FORESTUSEDECLARATIONNUMBER"] if len(cover) else [])})
                                             if len(decl) else [],
                    "vesilaki": c in VESILAKI, "korottava": False})
    return out


def all_habitats(area: config.Area, decl: gpd.GeoDataFrame) -> list[dict]:
    """Ilmoituskuviot ja rekisterin kohteet. Sama kohde kahteen kertaan (päällekkäin yli puolet pienemmästä)
    näytetään ilmoituskuviona, jolle merkitään `rekisterissa`."""
    hab = habitats(decl)
    out = []
    for r in registry(area, decl):
        same = [h for h in hab if h["metsalaki_10"]
                and h["geometry"].intersection(r["geometry"]).area > 0.5 * min(h["geometry"].area, r["geometry"].area)]
        for h in same:
            h["rekisterissa"] = True
        if not same:
            out.append(r)
    return hab + out


def preserved(area: config.Area, kohteet: list[dict], p: dict) -> None:
    """Säilyikö kirjattu kuvio: vahvistettu metsänpeitteen muutos (change.py, koko tarkastelujakso) kuvion
    metsäpikseleillä. Lisää kuhunkin kohteeseen kentän `sailyminen`. Tulos on varovainen: poimintahakkuu tai
    harvennus ei välttämättä vahvistu, ja pienen kuvion reunapikselit sekoittuvat naapurikuvioihin."""
    tif = area.out_dir / "muutos.tif"
    if not kohteet:
        return
    if not tif.exists():
        for h in kohteet:
            h["sailyminen"] = {"tila": "ei_arvioitavissa", "syy": "alueen muutosanalyysia ei ole"}
        return
    import numpy as np
    from rasterio import features

    from .change import read_band

    conf, tr = read_band(tif, "vahvistus_pvm")
    forest, _ = read_band(tif, "metsa")
    px_ha = config.params()["grid"]["resolution"] ** 2 / 1e4
    for h in kohteet:
        m = features.rasterize([(h["geometry"], 1)], out_shape=conf.shape, transform=tr).astype(bool)
        n, f = int(m.sum()), m & (forest > 0)
        # Kuvio voi ylittää tarkastelualueen reunan: arvioidaan sisäpuolinen osa ja kerrotaan sen ala
        res: dict = {"kuviolla_px": n, "metsaa_px": int(f.sum()), "arvioitu_ha": round(n * px_ha, 2)}
        if n < p["kuvio_min_px"]:
            res.update(tila="ei_arvioitavissa", syy="kuvio on liian pieni tai tarkastelualueen ulkopuolella")
        elif f.sum() < p["kuvio_min_metsaa"] * n:
            res.update(tila="ei_arvioitavissa", syy="kuvio ei ole metsämaskin mukaan metsää (esim. kallio tai avosuo)")
        else:
            ch = f & np.isfinite(conf)
            share = float(ch.sum() / f.sum())
            # Sisäosa ilman reunavyöhykettä: viereisen kuvion hakkuu sekoittuu 10 m:n pikseleissä pienen kuvion reunaan
            inner = h["geometry"].buffer(-p["kuvio_reuna_m"])
            fi = (features.rasterize([(inner, 1)], out_shape=conf.shape, transform=tr).astype(bool) & (forest > 0)
                  if not inner.is_empty else np.zeros_like(f))
            res["sisaosa_px"] = int(fi.sum())
            if fi.any():
                res["sisaosa_muuttunut_osuus"] = round(float((fi & np.isfinite(conf)).sum() / fi.sum()), 2)
            res.update(muuttunut_osuus=round(share, 2), muuttunut_ha=round(float(ch.sum() * px_ha), 2),
                       tila="muuttunut" if share >= p["kuvio_muuttunut"] else
                            "osittain" if share >= p["kuvio_osittain"] else "ei_muutosta")
            if ch.any():
                days = pd.to_datetime(conf[ch].astype(int), unit="D")
                res["ensimmainen"] = str(days.min().date())
                if h.get("saapui"):
                    res["ennen_ilmoitusta_osuus"] = round(float((days < pd.Timestamp(h["saapui"])).mean()), 2)
                # Avohakkuu vai harvennus: onko kuvio puuton uusimmassa selkeässä kuvassa (ortokuva on yleensä
                # muutosta vanhempi, MML päivittää 3–10 vuoden välein)
                got = _treeless(area, f, (forest > 0) & ~np.isfinite(conf) & ~m)
                if got is not None:
                    res.update(puuton_osuus=round(float(got[0].sum() / f.sum()), 2), puuton_pvm=str(got[1].date()))
        h["sailyminen"] = res


def _treeless(area, mask, reference):
    """pysyvyys.latest_treeless tänään, tai None jos alueella ei ole S2-välimuistia."""
    from . import pysyvyys

    if not (getattr(area, "cache_dir", None) and (area.cache_dir / "s2").exists()):
        return None
    return pysyvyys.latest_treeless(area.name, mask, reference, pd.Timestamp.today().normalize())


def _source(h: dict) -> str:
    """Mistä kohde on: ilmoitus (ja rekisteri) tai pelkkä Metsäkeskuksen rekisteri."""
    if h.get("rekisteri"):
        return "Metsäkeskuksen rekisteri"
    return f"ilmoitus {h['ilmoitus']}" + (", myös Metsäkeskuksen rekisterissä" if h.get("rekisterissa") else "")


def _preserved_text(h: dict) -> str:
    from .alerts import _fmt_d, _fmt_ha

    s = h.get("sailyminen") or {}
    if s.get("tila") in ("muuttunut", "osittain"):
        osa = (f", arvioitu {_fmt_ha(s['arvioitu_ha'])} ha:n osalta {_fmt_ha(h['ha'])} ha:sta"
               if h["ha"] and s["arvioitu_ha"] < 0.9 * h["ha"] else "")
        t = (f" Kuviolla ({_source(h)}: {_lc(h['elinymparisto'] or h['luontokohde'])}{osa}) on vahvistettu "
             f"metsänpeitteen muutos {s['muuttunut_osuus']:.0%}:lla metsäpikseleistä (noin {_fmt_ha(s['muuttunut_ha'])} ha, "
             f"ensimmäinen vahvistus {_fmt_d(s['ensimmainen'])})")
        if h.get("hakkuutapa"):
            t += f"; kuviolle ilmoitettu hakkuutapa: {h['hakkuutapa'].lower()}"
        if s.get("ennen_ilmoitusta_osuus", 0) >= 0.5:
            t += f"; suurin osa muutoksesta vahvistui ennen ilmoituksen saapumista ({_fmt_d(h['saapui'])})"
        return (t + "." + _treeless_text(s)).replace("%", " %")
    return ""


def _treeless_text(s: dict) -> str:
    """Puuttomuus uusimmassa selkeässä S2-kuvassa (lajit.preserved) lauseena, tai tyhjä."""
    from .alerts import _fmt_d

    if s.get("puuton_osuus") is None:
        return ""
    t = (f" Uusimmassa selkeässä Sentinel-2-kuvassa ({_fmt_d(s['puuton_pvm'])}) puuttomia on "
         f"{s['puuton_osuus']:.0%} kuvion metsäpikseleistä")
    if s["puuton_osuus"] < 0.15:
        return t + ", eli puustoa on jäljellä (muutos voi olla harvennus tai muu osittainen hakkuu)."
    return t + "."


def annotate(area: config.Area, alerts: list[dict], p: dict) -> list[dict]:
    """Liittää hälytyksiin kentän `luontoarvot` (lajit, elinympäristöt, teksti) ja korotuksen
    `luontoarvo`, kun lähellä on liitteen IV tai erityisesti suojeltavan lajin havainto tai ilmoitukseen on kirjattu
    Natura 2000 -alue tai liito-oravan esiintymisalue. Lupasignaalit ohitetaan:
    niiden alue on rakennusten sijainti, ei raivattava metsä."""
    from shapely.geometry import shape

    from . import pienvedet
    from .alerts import declarations_raw

    dist = p["distance_m"]
    obs = observations(area)
    decl = declarations_raw(area)
    hab = all_habitats(area, decl)
    pv_layers = pienvedet.layers(area)
    if (obs is None or obs.empty) and not hab and pv_layers is None:
        return alerts
    for a in alerts:
        if a["tyyppi"] == "lupasignaali" or not a.get("geometria"):
            continue
        geom = gpd.GeoSeries([shape(a["geometria"])], crs=4326).to_crs(area.crs).iloc[0]
        lajit = []
        if obs is not None and not obs.empty:
            near = obs[obs.distance(geom) <= dist].copy()
            if len(near):
                near["etaisyys"] = near.distance(geom)
                lajit = _summary(near)
        osuvat = [h for h in hab if _overlaps(h["geometry"], geom)]
        preserved(area, [h for h in osuvat if "sailyminen" not in h], p)
        kohteet = [{k: v for k, v in h.items() if k != "geometry"} for h in osuvat]
        pv = pienvedet.near(pv_layers, geom, dist) if pv_layers else []
        if not lajit and not kohteet and not pv:
            continue
        # Teksti erillisenä kenttänä: sivu näyttää lajit rakenteisena listana, kuvaus pysyy hälytyksen omana
        a["luontoarvot"] = {"lajit": lajit, "elinymparistot": kohteet, "pienvedet": pv, "etaisyys_m": dist,
                            "teksti": (_text(lajit, kohteet, dist) + pienvedet.text(pv, dist)).strip()}
        if pienvedet.notable(pv):
            a["korotukset"] = a["korotukset"] + ["pienvesi"]
        if any(s["liite_iv"] or s["erityisesti_suojeltava"] for s in lajit) or any(h["korottava"] for h in kohteet):
            a["korotukset"] = a["korotukset"] + ["luontoarvo"]
        # Osittainen muutos voi pienellä kuviolla olla naapurikuvion hakkuun reunaa: vain tekstiin, ei korotusta
        if any((h.get("sailyminen") or {}).get("tila") == "muuttunut" for h in kohteet):
            a["korotukset"] = a["korotukset"] + ["luontokohde_muuttunut"]
        if lajit:
            a["todisteet"] = a["todisteet"] + [{
                "lahde": "Lajitietokeskus, laji.fi (julkiset havainnot, aineistokohtainen lisenssi)",
                "tunniste": s["tieteellinen"], "url": s["url"],
                "kuvaus": f"{s['laji']}: {s['havaintoja']} havaintoa, lähin {_fmt_dist(s['etaisyys_m'])}"} for s in lajit]
    return alerts


def habitat_alerts(area: config.Area, current: list[dict], decl: gpd.GeoDataFrame, zone, p: dict) -> list[dict]:
    """Luontokohdekuviot hälytysten ulkopuolella (PLAN §14): oma hälytys (taso 0, tyyppi `luontokohde`), kun
    ilmoitukseen kirjatulla kuviolla on vahvistettu muutos vähintään `kuvio_muuttunut` osuudella ja ensimmäinen
    vahvistus on `kuvio_halytys_alkaen` jälkeen. Hälytysten alueelle osuvat kuviot ovat jo hälytyksen
    `luontoarvot`-kentässä. Prioriteetti korkea hankevyöhykkeellä tai maankäyttömuodon muutoksen ilmoituksessa,
    muuten seuranta: metsälain 10 §:n kohteen hakkuu on metsälain asia eikä välttämättä liity hankkeeseen."""
    from shapely.geometry import box, shape
    from shapely.ops import unary_union

    from .alerts import METSAKESKUS_KARTTA, _fmt_d, _fmt_ha, _wgs

    # Hälytysten geometria on WGS84:ssä (sivua varten), kuviot alueen koordinaatistossa
    taken = list(gpd.GeoSeries([shape(a["geometria"]) for a in current
                                if a.get("geometria") and a["tyyppi"] != "lupasignaali"], crs=4326).to_crs(area.crs))
    inside = box(*area.bbox)
    cand = [h for h in all_habitats(area, decl) if h["geometry"].intersects(inside)
            and not any(_overlaps(h["geometry"], g) for g in taken)]
    preserved(area, cand, p)
    alku = pd.Timestamp(p["kuvio_halytys_alkaen"])
    # Oma hälytys vain, kun myös kuvion sisäosa (ilman reunavyöhykettä) on muuttunut: pienillä kuvioilla
    # viereisen kuvion hakkuu riittää muuten täyttämään ehdon (21.10.: rekisterikohteet rajattu usein hakkuun ulkopuolelle)
    hits = [h for h in cand if h["sailyminen"].get("tila") == "muuttunut"
            and pd.Timestamp(h["sailyminen"]["ensimmainen"]) >= alku
            and h["sailyminen"].get("sisaosa_px", 0) >= p["kuvio_min_px"]
            and h["sailyminen"].get("sisaosa_muuttunut_osuus", 0) >= p["kuvio_muuttunut"]]
    ap = config.params()["alerts"]
    luc = {str(r.FORESTUSEDECLARATIONNUMBER) for r in decl.itertuples()
           if _code(getattr(r, "CUTTINGPURPOSE", None)) in ap["l1_cutting_purposes"]
           or _code(getattr(r, "CUTTINGREALIZATIONPRACTICE", None)) in ap["l1_realization_practices"]}
    # Ilmoituskuviot ilmoituksittain, rekisterin kohteet kukin omanaan
    groups: dict[str, list[dict]] = {}
    for h in hits:
        groups.setdefault(f"R{h['tunniste']}" if h.get("rekisteri") else h["ilmoitus"], []).append(h)
    out = []
    for key in sorted(groups):
        hs = groups[key]
        reg = hs[0].get("rekisteri", False)
        ilmoitukset = sorted({i for h in hs for i in h.get("ilmoitukset", [])}) if reg else [key]
        viereiset = sorted({i for h in hs for i in h.get("viereiset_ilmoitukset", [])})
        geom = unary_union([h["geometry"] for h in hs])
        on_zone = zone is not None and geom.intersects(zone)
        is_luc = any(i in luc for i in ilmoitukset)
        ha = sum(h["sailyminen"]["muuttunut_ha"] for h in hs)
        first = min(h["sailyminen"]["ensimmainen"] for h in hs)
        nimet = ", ".join(sorted({_lc(h["elinymparisto"] or h["luontokohde"]) for h in hs}))
        kohteet = [{k: v for k, v in h.items() if k != "geometry"} for h in hs]
        tavat = sorted({h["hakkuutapa"].lower() for h in hs if h.get("hakkuutapa")})
        m10 = any(h["metsalaki_10"] for h in hs)
        # Puuton kuvio = avohakkuu, ei harvennus. Merkintä ei nosta prioriteettia: kaukana hankkeista olevat
        # avohakkuut veisivät nostot datakeskuskohteilta (21.10.: 15 hälytystä olisi noussut korkeaksi)
        ss = [h["sailyminen"] for h in hs if h["sailyminen"].get("puuton_osuus") is not None]
        pu = {"puuton_osuus": round(sum(s["puuton_osuus"] * s["metsaa_px"] for s in ss)
                                    / sum(s["metsaa_px"] for s in ss), 2),
              "puuton_pvm": min(s["puuton_pvm"] for s in ss)} if ss else {}
        puuton = pu.get("puuton_osuus", 0) >= p["kuvio_puuton"]
        puu_t = _treeless_text(pu).replace("kuvion", "kuvioiden" if len(hs) > 1 else "kuvion").replace("%", " %")
        if reg:
            otsikko = f"Metsäkeskuksen rekisterin luontokohde muuttunut: {nimet} ({_fmt_ha(ha)} ha)"
            alku_t = (f"Metsäkeskuksen rekisterissä on metsälain 10 §:n erityisen tärkeä elinympäristö ({nimet}, "
                      f"kuvio {_fmt_ha(hs[0]['ha'])} ha). "
                      + (f"Kohteen alueelle on tehty metsänkäyttöilmoitus {', '.join(ilmoitukset)}. " if ilmoitukset
                         else "Kohteen alueelle ei ole tarkastelujakson aineistossa metsänkäyttöilmoitusta"
                         + (f"; viereiselle kuviolle on ilmoitus {', '.join(viereiset)} (kohde voi olla rajattu sen "
                            "ulkopuolelle). " if viereiset else ". ")))
            kuvio_t = "Kohteella"
        else:
            otsikko = f"Ilmoitukseen kirjattu luontokohde muuttunut: {nimet} ({_fmt_ha(ha)} ha)"
            alku_t = (f"Metsänkäyttöilmoitukseen {key} (saapui {_fmt_d(hs[0]['saapui'])}) on kirjattu "
                      f"{'metsälain 10 §:n erityisen tärkeä elinympäristö' if m10 else 'luontokohde'} ({nimet}). ")
            kuvio_t = "Kuviolla"
        out.append({
            "id": f"{area.name}:L:{key}",
            "alue": area.name, "taso": 0, "tyyppi": "luontokohde",
            "otsikko": otsikko,
            "kuvaus": (alku_t + f"{kuvio_t} on vahvistettu metsänpeitteen muutos noin {_fmt_ha(ha)} ha:n alalla "
                       f"(ensimmäinen vahvistus {_fmt_d(first)})."
                       + (f" {'Ilmoitettu hakkuutapa' if reg else 'Kuviolle ilmoitettu hakkuutapa'}: {', '.join(tavat)}."
                          if tavat else "")
                       + puu_t
                       + (" Kohde on hankevyöhykkeellä." if on_zone else "")
                       + (" Ilmoituksen tarkoitus on maankäyttömuodon muutos." if is_luc else "")
                       + " Muutos ei kerro, onko toimenpide ollut luvallinen: elinympäristön ominaispiirteiden "
                         "säilyttämisen ja mahdollisen poikkeusluvan arvioi Metsäkeskus."),
            "jatkotoimi": ("Tarkista muutos uusimmasta Sentinel-2-kuvasta; ortokuva näyttää yleensä tilanteen ennen "
                           "muutosta. Kysy tarvittaessa Metsäkeskukselta, "
                           + ("onko kohteen alueella tehty toimenpiteitä ilman metsänkäyttöilmoitusta tai muulla "
                              "luvalla (esim. rakentaminen), " if reg and not ilmoitukset else
                              "onko kohdetta käsitelty ilmoituksen mukaisesti ")
                           + "ja onko sille myönnetty metsälain 11 §:n mukainen poikkeuslupa."),
            "tapahtuma_pvm": first,
            "pinta_ala_ha": round(ha, 1), "pinta_alan_lahde": "havaittu",
            "korotukset": ["luontokohde_muuttunut"] + (["hankevyohykkeella"] if on_zone else [])
                          + (["maankayttomuodon_muutos"] if is_luc else [])
                          + (["luontoarvo"] if any(h["korottava"] for h in hs) else [])
                          + (["kuvio_puuton"] if puuton else [])
                          + (["ei_ilmoitusta"] if reg and not ilmoitukset and not viereiset else []),
            "prioriteetti": "korkea" if on_zone or is_luc else "seuranta",
            "hanke": [], "geometria": _wgs(geom, area.crs),
            "luontoarvot": {"lajit": [], "elinymparistot": kohteet, "pienvedet": [], "etaisyys_m": p["distance_m"],
                            "teksti": _text([], kohteet, p["distance_m"]).strip()},
            "todisteet": [({"lahde": "Suomen metsäkeskus, erityisen tärkeät elinympäristökuviot (CC BY 4.0)",
                            "tunniste": f"habitat.{h['tunniste']}", "url": METSAKESKUS_KARTTA,
                            "kuvaus": f"{h['elinymparisto']}, kuvio {_fmt_ha(h['ha'])} ha"} if reg else
                           {"lahde": "Suomen metsäkeskus, metsänkäyttöilmoitukset (CC BY 4.0)", "tunniste": key,
                            "url": METSAKESKUS_KARTTA,
                            "kuvaus": f"{(h['elinymparisto'] or h['luontokohde'])}, kuvio {_fmt_ha(h['ha'])} ha"})
                          for h in hs]
                         + [{"lahde": "Suomen metsäkeskus, metsänkäyttöilmoitukset (CC BY 4.0)", "tunniste": i,
                             "url": METSAKESKUS_KARTTA, "kuvaus": "ilmoitus kohteen alueella"}
                            for i in (ilmoitukset if reg else [])]
                         + [{"lahde": "Sentinel-2 ja Sentinel-1 (Copernicus), oma muutostunnistus", "tunniste": "muutos.tif",
                             "url": None, "kuvaus": "vahvistettu muutos kuvion metsäpikseleillä"}],
            "menetelma": (f"Luontokohde: metsänkäyttöilmoitukseen kirjattu metsälain 10 §:n elinympäristö "
                          f"(HABITATCODE) tai muu luontokohde (OTHERHABITATCODE) tai Metsäkeskuksen rekisterin "
                          f"erityisen tärkeä elinympäristö (habitat-rajapinta), joka ei osu muuhun hälytykseen. "
                          f"Vahvistettu muutos vähintään {p['kuvio_muuttunut']:.0%} kuvion metsäpikseleistä "
                          f"tarkastelualueen sisällä ja myös kuvion sisäosassa ({p['kuvio_reuna_m']} m reunavyöhyke "
                          f"pois), ensimmäinen vahvistus {_fmt_d(alku)} jälkeen. Puuton = NDVI "
                          f"alle muuttumattoman metsän 10. persentiilin uusimmassa selkeässä kuvassa; merkintä, kun vähintään "
                          f"{p['kuvio_puuton']:.0%} kuvion metsäpikseleistä on puuttomia (avohakkuu erottuu näin "
                          f"harvennuksesta). Prioriteetti korkea hankevyöhykkeellä tai maankäyttömuodon muutoksen "
                          f"ilmoituksessa.").replace("%", " %"),
        })
    return out


def run(area_name: str, margin_m: float = 2000) -> int:
    """Vain lajihavainnot välimuistiin (ref.gpkg), esim. kun aiemmin haetuille alueille lisätään havainnot
    ennen seuraavaa viikkoajoa. Samat rajat kuin fetch_ref.run."""
    area = config.area(area_name)
    b = area.bbox
    g = fetch((b[0] - margin_m, b[1] - margin_m, b[2] + margin_m, b[3] + margin_m), area.crs)
    log.info("%-20s %5d lajihavaintoa", area_name, len(g))
    if len(g):
        g.to_file(area.cache_dir / "ref.gpkg", layer=LAYER, driver="GPKG")
    return len(g)

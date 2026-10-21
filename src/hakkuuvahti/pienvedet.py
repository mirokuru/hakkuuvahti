"""Pienvedet: lähteet ja purot hälytysten lähellä (PLAN §14).

Lähteet:
- MML:n maastotietokanta (OGC API Features, CC BY 4.0): lähteet (kohdeluokka 36100) ja 2–5 m:n virtavedet (36312).
  Alle 2 m:n virtavesiä (36311) ei käytetä: niissä on sekä kaivettuja ojia että luonnonuomia, eikä mutkaisuus erota
  niitä (kalibrointi 21.10.2026: mutkainen uoma 62 %:lla kirjatuista pienvesikuvioista mutta myös 38 %:lla muista
  luontokohdekuvioista). Norot puuttuvat maastotietokannasta lähes kokonaan.
- SYKE, PUROHELMI (WFS, CC BY 4.0): pienten virtavesien habitaatin ennustettu luonnontilaisuusluokka 1–5
  (1 suojeluarvo vähäinen … 5 täysin luonnontilainen), tarkkuusluokittain. Mallin luokka on arvio, ei
  maastotarkistus: moni metsänkäyttöilmoitukseen kirjattu puro on luokassa 1.

Lähde, Purohelmen uoma tai 2–5 m:n virtavesi löytyi 35 %:lta kirjatuista pienvesikuvioista ja 2 %:lta muista
luontokohdekuvioista. Puuttuminen ei siis kerro, ettei alueella ole pienvesiä. Luonnontilan arvioi viranomainen.
"""
from __future__ import annotations

import logging
import os

import geopandas as gpd
import pandas as pd
import requests

from . import config

log = logging.getLogger(__name__)
TIMEOUT = 300
LAHTEET, VIRTAVEDET, PUROT = "mtk_lahteet", "mtk_virtavedet", "purohelmi"
LAYERS = (LAHTEET, VIRTAVEDET, PUROT)
CRS_URI = "http://www.opengis.net/def/crs/EPSG/0/{}"
TARKKUUS = {"tarkka": "tarkka", "keskitarkka": "keskitarkka", "epatarkka": "epätarkka"}
PUROHELMI_CLASS = {1: "suojeluarvo vähäinen", 2: "tila voimakkaasti heikentynyt", 3: "tila heikentynyt",
                   4: "tila vain hieman heikentynyt", 5: "täysin luonnontilainen"}


def _epsg(crs) -> int:
    from pyproj import CRS

    return CRS.from_user_input(crs).to_epsg()


def mtk_get(collection: str, bbox: tuple, crs, **filters) -> gpd.GeoDataFrame:
    """MML:n maastotietokannan kokoelma bboxista, sivutettuna next-linkeillä (enintään 10 000 / sivu)."""
    src = config.sources()["reference"]["mml"]
    key = os.environ.get(src["key_env"])
    if not key:
        raise RuntimeError(f"{src['key_env']} puuttuu")
    uri = CRS_URI.format(_epsg(crs))
    url = f"{src['maastotiedot']}/collections/{collection}/items"
    params = {"f": "json", "limit": 10000, "bbox": ",".join(map(str, bbox)), "bbox-crs": uri, "crs": uri,
              "api-key": key, **filters}
    frames = []
    while url:
        r = requests.get(url, params=params, timeout=TIMEOUT)
        r.raise_for_status()
        d = r.json()
        if d.get("features"):
            frames.append(gpd.GeoDataFrame.from_features(d["features"], crs=crs))
        # next-linkissä on jo kaikki parametrit (myös avain)
        url = next((l["href"] for l in d.get("links", []) if l.get("rel") == "next"), None)
        params = None
    if not frames:
        return gpd.GeoDataFrame(geometry=[], crs=crs)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=crs)


def lahteet(bbox: tuple, crs) -> gpd.GeoDataFrame:
    g = mtk_get("lahde", bbox, crs)
    return g[["mtk_id", "sijaintitarkkuus", "geometry"]] if len(g) else g


def virtavedet(bbox: tuple, crs) -> gpd.GeoDataFrame:
    """Vain 2–5 m:n virtavedet (36312), ks. moduulin kuvaus."""
    g = mtk_get("virtavesikapea", bbox, crs, kohdeluokka=36312)
    return g[["mtk_id", "sijaintitarkkuus", "geometry"]] if len(g) else g


def purot(bbox: tuple, crs) -> gpd.GeoDataFrame:
    from .fetch_ref import wfs_get

    ph = config.sources()["reference"]["purohelmi"]
    frames = []
    for tarkkuus, layer in ph["layers"].items():
        f = wfs_get(ph["url"], layer, ph["geometry"], bbox, crs)
        if len(f):
            f = f[["tunniste", "ennluontil", "valumaala", "uomapituus", "geometry"]].copy()
            f["tarkkuus"] = tarkkuus
            frames.append(f)
    return (gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=crs) if frames
            else gpd.GeoDataFrame(geometry=[], crs=crs))


FETCH = {LAHTEET: lahteet, VIRTAVEDET: virtavedet, PUROT: purot}


def layers(area: config.Area) -> dict[str, gpd.GeoDataFrame] | None:
    """Tallennetut tasot ref.gpkg:stä, tai None jos niitä ei ole haettu."""
    import pyogrio

    if getattr(area, "cache_dir", None) is None:
        return None
    f = area.cache_dir / "ref.gpkg"
    if not f.exists():
        return None
    have = {n for n, _ in pyogrio.list_layers(f)}
    if not have & set(LAYERS):
        return None
    return {n: gpd.read_file(f, layer=n) if n in have else gpd.GeoDataFrame(geometry=[], crs=area.crs)
            for n in LAYERS}


def _dist(m: float) -> str:
    return "alueella tai reunalla" if m < 10 else f"{m:.0f} m päässä"


def near(L: dict[str, gpd.GeoDataFrame], geom, dist: float) -> list[dict]:
    """Pienvedet enintään `dist` päässä geometriasta: lähteet ja Purohelmen uomajaksot yksittäin, 2–5 m:n
    virtavedet yhtenä rivinä (vain, jos Purohelmen uomaa ei ole lähellä: ne ovat usein sama uoma)."""
    out = []
    g = L[LAHTEET]
    if len(g):
        g = g.assign(d=g.distance(geom))
        for r in g[g.d <= dist].sort_values("d").itertuples():
            out.append({"tyyppi": "lähde", "tunniste": f"mtk:{r.mtk_id}", "lahde": "MML, maastotietokanta",
                        "etaisyys_m": round(float(r.d))})
    g = L[PUROT]
    if len(g):
        g = g.assign(d=g.distance(geom))
        g = g[g.d <= dist].sort_values("d").drop_duplicates("tunniste")
        for r in g.itertuples():
            k = int(r.ennluontil)
            out.append({"tyyppi": "puro", "tunniste": f"purohelmi:{r.tunniste}", "lahde": "SYKE, PUROHELMI-malli",
                        "etaisyys_m": round(float(r.d)),
                        "luokka": k, "luonnontila": PUROHELMI_CLASS.get(k), "tarkkuus": TARKKUUS[r.tarkkuus],
                        "valuma_km2": round(float(r.valumaala), 1)})
    g = L[VIRTAVEDET]
    if len(g) and not any(o["tyyppi"] == "puro" for o in out):
        d = g.distance(geom)[lambda x: x <= dist]
        if len(d):
            out.append({"tyyppi": "virtavesi", "tunniste": "mtk:36312", "lahde": "MML, maastotietokanta",
                        "etaisyys_m": round(float(d.min())),
                        "kpl": int(len(d))})
    return out


def notable(pv: list[dict]) -> bool:
    """Korotus `pienvesi`: lähde tai luonnontilaiseksi ennustettu puro (luokka 4–5, ei epätarkka ennuste)."""
    return any(o["tyyppi"] == "lähde" or (o.get("luokka", 0) >= 4 and o["tarkkuus"] != "epätarkka") for o in pv)


def text(pv: list[dict], dist: float) -> str:
    if not pv:
        return ""

    parts = [f"lähde (maastotietokanta; {_dist(o['etaisyys_m'])})" for o in pv if o["tyyppi"] == "lähde"]
    purot = [o for o in pv if o["tyyppi"] == "puro"]
    if purot:
        # Uomajaksoja voi olla kymmenkunta: luokittain, paras luokka ensin
        by = {}
        for o in purot:
            by.setdefault((o["luokka"], o["luonnontila"]), []).append(o)
        luokat = ", ".join(f"{t} {len(os_)}" for (k, t), os_ in sorted(by.items(), reverse=True))
        epa = sum(o["tarkkuus"] == "epätarkka" for o in purot)
        n = len(purot)
        parts.append(f"{'puro' if n == 1 else f'{n} puron uomajaksoa'} (Purohelmi-mallin ennustettu luonnontila: "
                     f"{luokat}{f'; ennusteista {epa} epätarkkoja' if epa else ''}; lähin "
                     f"{_dist(min(o['etaisyys_m'] for o in purot))})")
    parts += [f"2–5 m:n virtavesi (maastotietokanta; {_dist(o['etaisyys_m'])})" for o in pv if o["tyyppi"] == "virtavesi"]
    return (f" Alueella tai enintään {dist:.0f} m:n päässä on pienvesiä: {'; '.join(parts)}. "
            "Lähteen, puron ja noron välitön lähiympäristö on metsälain 10 §:n erityisen tärkeä elinympäristö, jos "
            "se on luonnontilainen tai sen kaltainen, ja luonnontilaisen noron ja lähteen (ei Lapin maakunnassa) "
            "vaarantaminen on kielletty (vesilaki 2 luku 11 §). Luonnontilan arvioi viranomainen; mallin luokka ja "
            "kartta-aineisto eivät sitä ratkaise.")


def run(area_name: str, margin_m: float = 2000) -> int:
    """Hakee tasot yhdelle alueelle ref.gpkg:hen (sama rajaus kuin fetch_ref, joka hakee ne viikkoajossa)."""
    config.load_secrets()
    area = config.area(area_name)
    b = area.bbox
    bbox = (b[0] - margin_m, b[1] - margin_m, b[2] + margin_m, b[3] + margin_m)
    n = 0
    for name, fn in FETCH.items():
        g = fn(bbox, area.crs)
        log.info("%-16s %6d kohdetta", name, len(g))
        if len(g):
            g.to_file(area.cache_dir / "ref.gpkg", layer=name, driver="GPKG")
        n += len(g)
    return n

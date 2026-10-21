"""Viranomaisaineistot alueelle -> data/cache/<alue>/ref.gpkg (taso per aineisto).

Omistaja- tai kiinteistötietoja ei haeta eikä tallenneta (PLAN §9)."""
from __future__ import annotations

import io
import logging
import os

import geopandas as gpd
import pandas as pd
import requests

from . import config

# Suuret Natura-alueet (esim. Perämeren saaristo) ylittävät GDAL:n GeoJSON-kohteen oletusrajan (200 Mt)
os.environ.setdefault("OGR_GEOJSON_MAX_OBJ_SIZE", "0")

log = logging.getLogger(__name__)
TIMEOUT = 300
PAGE = 5000
# Kiinteistötunnukset poistetaan heti haun jälkeen (PLAN §9): Ryhdin lupa- ja rakennustiedoissa ne ovat mukana.
PRIVATE = {"property_identifier", "sijaintikiinteisto"}
PERMITS = "ryhti_lupa_rakennukset"
REKISTERI = "metsalaki_kohteet"


def first_seen(g: gpd.GeoDataFrame, out, layer: str) -> gpd.GeoDataFrame:
    """Lisää sarakkeen nahty_ensin: päivä, jona työkalu näki luvan ensimmäisen kerran (aiemmasta
    tilannekuvasta, muuten tänään). Ryhti kertoo vain viimeisimmän muokkauksen ajan."""
    from datetime import date

    g = g.copy()
    g["nahty_ensin"] = str(date.today())
    try:
        prev = gpd.read_file(out, layer=layer, ignore_geometry=True)
    except Exception:  # noqa: BLE001 - ensimmäinen haku
        return g
    if "nahty_ensin" in prev and "building_key" in prev:
        seen = dict(zip(prev.building_key, prev.nahty_ensin))
        g["nahty_ensin"] = [seen.get(k, d) for k, d in zip(g.building_key, g.nahty_ensin)]
    return g


def wfs_get(url: str, layer: str, geom: str, bbox: tuple, crs: str, cql: str | None = None,
            extra: dict | None = None) -> gpd.GeoDataFrame:
    """WFS 2.0 GetFeature GeoJSON:na, sivutettuna. Rajaus BBOX-suodattimella kohteen CRS:ssä."""
    flt = f"BBOX({geom},{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]},'{crs}')"
    if cql:
        flt += f" AND {cql}"
    frames, start = [], 0
    while True:
        params = dict(service="WFS", version="2.0.0", request="GetFeature", typeNames=layer,
                      outputFormat="application/json", srsName=crs, CQL_FILTER=flt,
                      count=PAGE, startIndex=start, **(extra or {}))
        r = requests.get(url, params=params, timeout=TIMEOUT)
        r.raise_for_status()
        g = gpd.read_file(io.BytesIO(r.content))
        if g.empty:
            break
        frames.append(g)
        if len(g) < PAGE:
            break
        start += PAGE
    if not frames:
        return gpd.GeoDataFrame(geometry=[], crs=crs)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=crs)


def ryhti_get(base: str, path: str, bbox_wgs84: tuple, crs: str) -> gpd.GeoDataFrame:
    url = f"{base}/{path}/items"
    params = {"f": "application/geo+json", "limit": 3000, "bbox": ",".join(map(str, bbox_wgs84))}
    frames = []
    while url:
        r = requests.get(url, params=params, timeout=TIMEOUT)
        r.raise_for_status()
        d = r.json()
        if d.get("features"):
            frames.append(gpd.GeoDataFrame.from_features(d["features"], crs=4326))
        url = next((ln["href"] for ln in d.get("links", []) if ln.get("rel") == "next"), None)
        params = None
    if not frames:
        return gpd.GeoDataFrame(geometry=[], crs=crs)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=4326).to_crs(crs)


def run(area_name: str, margin_m: float = 2000) -> None:
    config.load_secrets()
    area = config.area(area_name)
    src = config.sources()["reference"]
    b = area.bbox
    bbox = (b[0] - margin_m, b[1] - margin_m, b[2] + margin_m, b[3] + margin_m)
    out = area.cache_dir / "ref.gpkg"
    start, _ = config.time_range()
    # Ilmoitus on voimassa 3 vuotta: tarkastelujakson alussa voimassa olevat ilmoitukset mukaan
    decl_from = str(int(start[:4]) - 3) + start[4:]

    jobs = {}
    mk = src["metsakeskus"]
    s = mk["forestusedeclaration"]
    jobs["metsankayttoilmoitukset"] = lambda: wfs_get(s["url"], s["layer"], s["geometry"], bbox, area.crs,
                                                      f"DECLARATIONARRIVALDATE >= '{decl_from}'")
    h = mk["habitat"]
    jobs[REKISTERI] = lambda: wfs_get(h["url"], h["layer"], h["geometry"], bbox, area.crs)
    s2 = mk["forestmask"]
    jobs["metsamaski"] = lambda: wfs_get(s2["url"], s2["layer"], s2["geometry"], bbox, area.crs)

    syke = src["syke"]
    uid = os.environ.get(syke["userid_env"])
    extra = {"sykeuserid": uid} if uid else {}
    for group in ("protected_sites", "groundwater"):
        g = syke[group]
        for lname, ly in g["layers"].items():
            jobs[lname] = (lambda g=g, ly=ly: wfs_get(g["url"], ly["layer"], g["geometry"], bbox, area.crs,
                                                      extra=extra))
    from . import lajit

    jobs[lajit.LAYER] = lambda: lajit.fetch(bbox, area.crs)
    from . import pienvedet

    for lname, fn in pienvedet.FETCH.items():
        jobs[lname] = lambda fn=fn: fn(bbox, area.crs)
    ry = src["ryhti"]
    from pyproj import Transformer

    bbox_wgs = Transformer.from_crs(area.crs, 4326, always_xy=True).transform_bounds(*bbox)
    for cname, path in ry["collections"].items():
        jobs[f"ryhti_{cname}"] = lambda path=path: ryhti_get(ry["base"], path, bbox_wgs, area.crs)

    # Metsämaski on tilannekuva ENNEN muutosta: kun Metsäkeskus päivittää maskin, raivatut
    # alueet katoavat siitä. Siksi ensimmäinen haettu maski säilytetään.
    import pyogrio

    existing = {n for n, _ in pyogrio.list_layers(out)} if out.exists() else set()
    if "metsamaski" in existing:
        log.info("metsamaski: säilytetään aiempi tilannekuva")
        jobs.pop("metsamaski")

    for name, fn in jobs.items():
        try:
            g = fn()
        except Exception as e:  # noqa: BLE001 - yksi rikkinäinen rajapinta ei kaada koko hakua
            log.warning("%s epäonnistui: %s", name, e)
            continue
        log.info("%-36s %5d kohdetta", name, len(g))
        if g.empty:
            continue
        g = g.drop(columns=[c for c in g.columns if c in PRIVATE])
        if name == PERMITS:
            g = first_seen(g, out, name)
        # GeoPackage ei tue sekalaisia/listatyyppejä: muunnetaan objektit tekstiksi
        for col in g.columns:
            if col != "geometry" and g[col].dtype == object:
                g[col] = g[col].map(lambda v: v if v is None or isinstance(v, str) else str(v))
        g.to_file(out, layer=name, driver="GPKG")

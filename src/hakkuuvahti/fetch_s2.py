"""Sentinel-2 L2A (Earth Search, collection 1) -> pilvimaskatut heijastukset EPSG:3067-hilassa.

Tallennetaan heijastukset (int16, x10000) eikä valmiita indeksejä, jotta indeksejä voi
muuttaa ilman uudelleenlatausta, ja jotta ennen/jälkeen-kuvat saadaan samasta datasta."""
from __future__ import annotations

import logging

import numpy as np
import odc.stac
import rioxarray  # noqa: F401 - rekisteröi .rio-aksessorin
import pandas as pd
import xarray as xr
from pystac_client import Client
from scipy import ndimage

from . import config
from .stacio import cached_monthly, configure_rio

log = logging.getLogger(__name__)

REFL = ["blue", "green", "red", "nir", "swir16", "swir22"]
NODATA = -32768


def _mask(scl: np.ndarray, cloud: np.ndarray, p: dict) -> np.ndarray:
    """True = kelvollinen pikseli. SCL-luokat + L2A-pilvitodennäköisyys, laajennettuna."""
    bad = np.isin(scl, p["scl_mask"]) | (cloud > p.get("cloud_prob_max", 30))
    if p["dilate_px"]:
        st = ndimage.generate_binary_structure(2, 1)
        for i in range(bad.shape[0]):
            bad[i] = ndimage.binary_dilation(bad[i], st, iterations=p["dilate_px"])
    return ~bad


def search(area: config.Area, month: pd.Period) -> list:
    src = config.sources()["observation"]["sentinel2"]
    client = Client.open(src["stac"])
    return list(client.search(
        collections=[src["collection"]],
        bbox=area.bbox_wgs84(),
        datetime=f"{month.start_time:%Y-%m-%d}/{month.end_time:%Y-%m-%d}",
        query={"eo:cloud_cover": {"lt": config.params()["s2"]["max_cloud_cover"]}},
    ).items())


def load(area: config.Area, month: pd.Period, items: list) -> xr.Dataset | None:
    src = config.sources()["observation"]["sentinel2"]
    prm = config.params()
    p = prm["s2"]
    if not items:
        return None

    ds = odc.stac.load(
        items,
        bands=REFL + ["scl", "cloud"],
        crs=area.crs,
        resolution=prm["grid"]["resolution"],
        bbox=None,
        x=(area.bbox[0], area.bbox[2]),
        y=(area.bbox[1], area.bbox[3]),
        groupby="solar_day",
        resampling={"scl": "nearest", "cloud": "nearest", "*": "bilinear"},
        chunks={"x": prm["grid"]["chunk"], "y": prm["grid"]["chunk"]},
        pool=prm.get("fetch", {}).get("pool", 6),
    ).compute()

    valid = _mask(ds.scl.values, ds.cloud.values, p) & (ds.red.values > 0)
    frac = valid.reshape(valid.shape[0], -1).mean(axis=1)
    keep = frac >= p["min_valid_fraction"]
    log.info("%s: %d päivää, %d riittävän pilvettömiä", month, len(frac), keep.sum())
    if not keep.any():
        return None

    out = xr.Dataset(coords={"time": ds.time.values[keep], "y": ds.y, "x": ds.x})
    for b in REFL:
        # DN -> heijastus: DN * 0.0001 - 0.1, tallennetaan x10000 int16:na
        v = ds[b].values[keep].astype(np.int32) - 1000
        v = np.where(valid[keep], np.clip(v, -32767, 32767) * 1e-4, np.nan).astype(np.float32)
        out[b] = (("time", "y", "x"), v)
        out[b].encoding.update(_FillValue=NODATA, scale_factor=1e-4, dtype="int16")
    out["snow"] = (("time", "y", "x"), ((ds.scl.values[keep] == 11) & valid[keep]).astype(np.uint8))
    out["valid_fraction"] = ("time", frac[keep].astype(np.float32))
    out = out.rio.write_crs(area.crs)
    out.attrs.update(source=f"{src['stac']} {src['collection']}", note="heijastus = arvo * 1e-4")
    return out


def run(area_name: str) -> None:
    configure_rio()
    area = config.area(area_name)
    start, end = config.time_range()
    skip = set(config.params()["seasons"]["dark"])
    paths = cached_monthly(area.cache_dir / "s2", start, end, lambda m: search(area, m),
                          lambda m, items: load(area, m, items), skip_months=skip)
    log.info("S2 valmis: %d kuukautta", len(paths))

"""Sentinel-1 RTC (Planetary Computer) -> VV/VH-takaisinsironta (dB) EPSG:3067-hilassa.

RTC on maastokorjattu gamma0. Pilvetön ja ympärivuotinen, joten se kattaa kaamoksen ja
pilviset jaksot. Relatiivinen rata tallennetaan, koska takaisinsironta riippuu katselugeometriasta
ja pohjataso lasketaan ratakohtaisesti."""
from __future__ import annotations

import logging
from collections import defaultdict

import numpy as np
import odc.stac
import pandas as pd
import planetary_computer
import rioxarray  # noqa: F401 - rekisteröi .rio-aksessorin
import xarray as xr
from pystac_client import Client

from . import config
from .stacio import cached_monthly, configure_rio

log = logging.getLogger(__name__)


def search(area: config.Area, month: pd.Period) -> list:
    src = config.sources()["observation"]["sentinel1"]
    client = Client.open(src["stac"], modifier=planetary_computer.sign_inplace)
    items = list(client.search(
        collections=[src["collection"]],
        bbox=area.bbox_wgs84(),
        datetime=f"{month.start_time:%Y-%m-%d}/{month.end_time:%Y-%m-%d}",
    ).items())
    orbit = config.params()["s1"]["orbit"]
    if orbit is not None:
        items = [i for i in items if i.properties.get("sat:relative_orbit") == orbit]
    return items


def load(area: config.Area, month: pd.Period, items: list) -> xr.Dataset | None:
    src = config.sources()["observation"]["sentinel1"]
    prm = config.params()
    if not items:
        return None

    # Ryhmitellään (päivä, rata) -> yksi aikaleima per ylilento, jotta saman radan peräkkäiset
    # framet yhdistyvät mutta eri ratoja ei sekoiteta.
    groups: dict[tuple, list] = defaultdict(list)
    for it in items:
        # PC merkitsi (11/2026, myös vanhat kohteet) vh-assetin rooleiksi ["data", "overview"];
        # odc.stac ohittaa overview-roolin assetit kaistoina -> "No such band/alias: vh"
        for b in src["bands"]:
            if b in it.assets and it.assets[b].roles:
                it.assets[b].roles = [r for r in it.assets[b].roles if r != "overview"]
        groups[(it.datetime.date(), it.properties["sat:relative_orbit"])].append(it)

    layers = []
    for (day, rel), its in sorted(groups.items()):
        ds = odc.stac.load(
            its, bands=src["bands"], crs=area.crs, resolution=area.s1_resolution,
            x=(area.bbox[0], area.bbox[2]), y=(area.bbox[1], area.bbox[3]),
            groupby="solar_day", resampling="bilinear", pool=prm.get("fetch", {}).get("pool", 6),
        ).compute()
        vh = ds.vh.values[0]
        if np.isfinite(vh).mean() < 0.5 or np.nanmax(vh) <= 0:
            continue
        lay = xr.Dataset(coords={"y": ds.y, "x": ds.x})
        for b in src["bands"]:
            v = ds[b].values[0].astype(np.float32)
            v[v <= 0] = np.nan
            lay[f"{b}_db"] = (("y", "x"), 10 * np.log10(v))
        lay = lay.expand_dims(time=[pd.Timestamp(its[0].datetime).tz_localize(None)])
        lay["relative_orbit"] = ("time", [rel])
        lay["orbit_state"] = ("time", [its[0].properties.get("sat:orbit_state", "")])
        layers.append(lay)
    if not layers:
        return None
    out = xr.concat(layers, dim="time").sortby("time")
    for b in src["bands"]:
        out[f"{b}_db"].encoding.update(dtype="int16", scale_factor=0.01, _FillValue=-32768)
    log.info("%s: %d S1-ylilentoa", month, out.sizes["time"])
    out = out.rio.write_crs(area.crs)
    out.attrs.update(source=f"{src['stac']} {src['collection']}", note="gamma0 RTC, dB")
    return out


def run(area_name: str) -> None:
    configure_rio()
    area = config.area(area_name)
    start, end = config.time_range()
    paths = cached_monthly(area.cache_dir / "s1", start, end, lambda m: search(area, m),
                          lambda m, items: load(area, m, items))
    log.info("S1 valmis: %d kuukautta", len(paths))

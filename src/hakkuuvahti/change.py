"""Muutostunnistus (PLAN §3): jokainen uusi havainto saman vuodenajan pohjatasoon.

S2:  kasvu- ja siirtymäkausi: NDVI- ja NBR-pudotus, BSI-nousu
     lumikausi: kirkkauden ja NDSI:n nousu (avohakkuu on lumella vaalea, metsä tumma)
S1:  VH-takaisinsironnan lasku, pohjataso ratakohtaisesti, liukuva mediaani 3 ylilennosta
Vahvistus: pikseli on muuttunut, kun liputus toistuu >= confirm_n erillisessä havainnossa
(S2 tai S1) confirm_window_days päivän sisällä.

Tulos: out/<alue>/muutos.tif (QGIS) ja aikasarjakuva validointia varten."""
from __future__ import annotations

import logging
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from . import config
from .baseline import season_of, zscores

log = logging.getLogger(__name__)
EPOCH = np.datetime64("1970-01-01", "D")
BLOCK = 100  # riviä kerrallaan, rajoittaa muistinkäyttöä


# ---------------------------------------------------------------- lataus

def _indices(ds: xr.Dataset) -> dict[str, np.ndarray]:
    b, g, r, n, s1, s2 = (ds[k].values.astype(np.float32) for k in ("blue", "green", "red", "nir", "swir16", "swir22"))
    with np.errstate(divide="ignore", invalid="ignore"):
        return {
            "ndvi": (n - r) / (n + r),
            "nbr": (n - s2) / (n + s2),
            "bsi": ((s1 + r) - (n + b)) / ((s1 + r) + (n + b)),
            "ndsi": (g - s1) / (g + s1),
            "bright": (b + g + r) / 3,
        }


def load_s2(cache: Path) -> tuple[pd.DatetimeIndex, dict[str, np.ndarray], dict]:
    times, parts = [], {}
    grid = None
    for f in sorted(cache.glob("*.nc")):
        with xr.open_dataset(f) as ds:
            if grid is None:
                grid = {"x": ds.x.values, "y": ds.y.values}
            for k, v in _indices(ds).items():
                parts.setdefault(k, []).append(v.astype(np.float16))
            times.append(pd.DatetimeIndex(ds.time.values))
    idx = {k: np.concatenate(v) for k, v in parts.items()}
    t = times[0].append(times[1:]) if len(times) > 1 else times[0]
    return t, idx, grid


def load_s1(cache: Path, shape: tuple[int, int]) -> tuple[pd.DatetimeIndex, np.ndarray, np.ndarray]:
    """S1 voi olla karkeammassa hilassa (20 m). Se monistetaan S2:n 10 m:n hilaan; alueet on
    kohdistettu 100 m:n hilaan, joten pikselirajat osuvat kohdalleen."""
    times, vh, orbit = [], [], []
    for f in sorted(cache.glob("*.nc")):
        with xr.open_dataset(f) as ds:
            v = ds.vh_db.values.astype(np.float16)
            fy, fx = shape[0] // v.shape[1], shape[1] // v.shape[2]
            if (fy, fx) != (1, 1):
                v = v.repeat(fy, axis=1).repeat(fx, axis=2)
            times.append(pd.DatetimeIndex(ds.time.values))
            vh.append(v[:, :shape[0], :shape[1]])
            orbit.append(ds.relative_orbit.values)
    t = times[0].append(times[1:])
    return t, np.concatenate(vh), np.concatenate(orbit)


# ---------------------------------------------------------------- pistemäärät

def _normalize(score: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Vähennetään kunkin päivän alueellinen mediaani (metsäpikseleistä). Poistaa koko kuvaa
    koskevat siirtymät: lumitilanne, valaistus, kosteus, ilmakehä."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for i in range(score.shape[0]):
            m = np.nanmedian(score[i][mask].astype(np.float32))
            if np.isfinite(m):
                score[i] -= np.float16(m)
    return score


def s2_score(times: pd.DatetimeIndex, idx: dict[str, np.ndarray], forest: np.ndarray) -> np.ndarray:
    prm = config.params()
    c, by = prm["change"], prm["time"]["baseline_years"]
    season = season_of(times)
    T, H, W = idx["ndvi"].shape
    out = np.full((T, H, W), np.nan, dtype=np.float16)
    snow = season == "snow"
    for r0 in range(0, H, BLOCK):
        sl = np.s_[:, r0:r0 + BLOCK]
        z = {k: zscores(v[sl].astype(np.float32), times, season, c["min_std"][k], c["min_baseline_obs"], by)
             for k, v in idx.items()}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            veg = np.nanmean(np.stack([-z["ndvi"], -z["nbr"], z["bsi"]]), axis=0)
            snw = np.nanmean(np.stack([z["bright"], z["ndsi"]]), axis=0)
        out[sl] = np.where(snow[:, None, None], snw, veg)
    return _normalize(out, forest)


def s1_score(times: pd.DatetimeIndex, vh: np.ndarray, orbit: np.ndarray, forest: np.ndarray) -> np.ndarray:
    prm = config.params()
    c, by, n = prm["change"], prm["time"]["baseline_years"], prm["s1"]["smooth_n"]
    group = np.array([f"{s}_{o}" for s, o in zip(season_of(times), orbit)])
    T, H, W = vh.shape
    out = np.full((T, H, W), np.nan, dtype=np.float16)
    for r0 in range(0, H, BLOCK):
        sl = np.s_[:, r0:r0 + BLOCK]
        out[sl] = -zscores(vh[sl].astype(np.float32), times, group, c["min_std"]["vh_db"],
                           c["min_baseline_obs"], by)
    out = _normalize(out, forest)
    # Liukuva mediaani taaksepäin (kausaalinen: hälytys voidaan antaa heti viimeisestä kuvasta)
    sm = np.full_like(out, np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for i in range(T):
            sm[i] = np.nanmedian(out[max(0, i - n + 1):i + 1].astype(np.float32), axis=0)
    return sm


# ---------------------------------------------------------------- vahvistus

def confirm(events: list[tuple[np.datetime64, np.ndarray]], window_days: int, shape: tuple) -> dict:
    """events: aikajärjestyksessä (aika, liputus). Pikseli vahvistuu, kun kaksi erillistä
    liputusta osuu ikkunan sisään. Palauttaa ensimmäisen liputuksen ja vahvistuksen päivät."""
    nat = np.int32(-1)
    cand = np.full(shape, nat, np.int32)
    first = np.full(shape, nat, np.int32)
    conf = np.full(shape, nat, np.int32)
    nflag = np.zeros(shape, np.int16)
    for t, f in events:
        d = np.int32((np.datetime64(t, "D") - EPOCH).astype(int))
        f = f & (conf == nat)
        nflag += f
        ok = f & (cand != nat) & (d - cand <= window_days) & (d > cand)
        first[ok], conf[ok] = cand[ok], d
        restart = f & ~ok & ((cand == nat) | (d - cand > window_days))
        cand[restart] = d
    return {"first": first, "confirm": conf, "nflag": nflag}


# ---------------------------------------------------------------- tulosteet

def forest_mask(area: config.Area, grid: dict) -> np.ndarray:
    """Metsäkeskuksen metsämaski rasteriksi. Jos tasoa ei ole, käytetään koko aluetta."""
    from rasterio import features
    from rasterio.transform import from_origin

    import geopandas as gpd

    res = config.params()["grid"]["resolution"]
    tr = from_origin(grid["x"][0] - res / 2, grid["y"][0] + res / 2, res, res)
    shape = (len(grid["y"]), len(grid["x"]))
    try:
        g = gpd.read_file(area.cache_dir / "ref.gpkg", layer="metsamaski")
    except Exception:  # noqa: BLE001
        log.warning("metsämaski puuttuu (aja `hakkuuvahti ref`), käytetään koko aluetta")
        return np.ones(shape, bool)
    return features.rasterize(((geom, 1) for geom in g.geometry), out_shape=shape, transform=tr).astype(bool)


def write_geotiff(path: Path, bands: dict[str, np.ndarray], grid: dict, crs: str) -> None:
    import rasterio
    from rasterio.transform import from_origin

    res = config.params()["grid"]["resolution"]
    tr = from_origin(grid["x"][0] - res / 2, grid["y"][0] + res / 2, res, res)
    arrs = list(bands.values())
    with rasterio.open(path, "w", driver="GTiff", height=arrs[0].shape[0], width=arrs[0].shape[1],
                       count=len(arrs), dtype="float32", crs=crs, transform=tr, nodata=np.nan,
                       compress="deflate") as dst:
        for i, (name, a) in enumerate(bands.items(), 1):
            dst.write(a.astype(np.float32), i)
            dst.set_band_description(i, name)


def run(area_name: str) -> dict:
    area = config.area(area_name)
    prm = config.params()["change"]
    s2_thr, s1_thr = prm["z_threshold"], prm.get("s1_z_threshold", prm["z_threshold"])

    log.info("ladataan S2")
    t2, idx, grid = load_s2(area.cache_dir / "s2")
    forest = forest_mask(area, grid)
    log.info("S2: %d havaintoa, metsää %.0f %%", len(t2), 100 * forest.mean())
    sc2 = s2_score(t2, idx, forest)
    del idx

    events = [(t, (sc2[i] > s2_thr) & forest) for i, t in enumerate(t2.values)]
    sc1, t1 = None, pd.DatetimeIndex([])
    if any((area.cache_dir / "s1").glob("*.nc")):
        log.info("ladataan S1")
        t1, vh, orbit = load_s1(area.cache_dir / "s1", forest.shape)
        sc1 = s1_score(t1, vh, orbit, forest)
        del vh
        events += [(t, (sc1[i] > s1_thr) & forest) for i, t in enumerate(t1.values)]
    events.sort(key=lambda e: e[0])
    log.info("vahvistetaan %d havainnosta", len(events))
    res = confirm(events, prm["confirm_window_days"], forest.shape)

    def as_date(a):
        return np.where(a >= 0, a, np.nan).astype(np.float32)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        bands = {
            "ensimmainen_pvm": as_date(res["first"]),     # päiviä 1970-01-01 alkaen
            "vahvistus_pvm": as_date(res["confirm"]),
            "liputuksia": res["nflag"].astype(np.float32),
            "s2_max_z": np.nanmax(sc2.astype(np.float32), axis=0),
            "metsa": forest.astype(np.float32),
        }
    tif = area.out_dir / "muutos.tif"
    write_geotiff(tif, bands, grid, area.crs)
    log.info("kirjoitettu %s", tif)

    from . import validate

    return validate.timeseries(area, grid, forest, t2, sc2, t1, sc1, res, s2_thr, s1_thr)

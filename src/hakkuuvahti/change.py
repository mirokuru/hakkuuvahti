"""Muutostunnistus (PLAN §3): jokainen uusi havainto saman vuodenajan pohjatasoon.

S2:  lumeton pikseli: NDVI- ja NBR-pudotus, BSI-nousu saman vuodenajan lumettomiin havaintoihin
     lumipikseli: kirkkauden ja NDSI:n nousu lumipohjatasoon (avohakkuu on lumella vaalea)
     Lumitila ratkaistaan pikseleittäin SCL:stä, ei kuukaudesta: sulamisaika vaihtelee vuosittain.
S1:  VH-takaisinsironnan lasku, pohjataso ratakohtaisesti, liukuva mediaani 3 ylilennosta
Vahvistus: pikseli on muuttunut, kun liputus toistuu >= confirm_n erillisessä havainnossa
(S2 tai S1) confirm_window_days päivän sisällä JA liputettujen osuus ehdokkaan jälkeisistä
kelvollisista havainnoista on >= confirm_ratio (pysyvyys erottaa raivauksen kohinasta).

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
    def nd(a, c):
        # Normalisoitu erotus. Heijastus voi olla hieman negatiivinen (L2A-offset), jolloin nimittäjä
        # lähestyy nollaa: rajataan [-1, 1], muuten float16-muunnos ylivuotaa äärettömäksi.
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.clip((a - c) / (a + c), -1, 1)

    return {
        "ndvi": nd(n, r),
        "nbr": nd(n, s2),
        "bsi": nd(s1 + r, n + b),
        "ndsi": nd(g, s1),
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
            parts.setdefault("snow", []).append(ds.snow.values.astype(bool))
            times.append(pd.DatetimeIndex(ds.time.values))
    idx = {k: np.concatenate(v) for k, v in parts.items()}
    t = times[0].append(times[1:]) if len(times) > 1 else times[0]
    return t, idx, grid


def speckle_filter(db: np.ndarray, size: int) -> np.ndarray:
    """Boxcar-suodatus lineaarisella teholla, NaN-pikselit ohitetaan. (T, H, W) dB -> dB."""
    if size <= 1:
        return db
    from scipy.ndimage import uniform_filter

    lin = np.power(10, db.astype(np.float32) / 10)
    ok = np.isfinite(lin)
    lin[~ok] = 0
    num = uniform_filter(lin, size=(1, size, size), mode="nearest")
    den = uniform_filter(ok.astype(np.float32), size=(1, size, size), mode="nearest")
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 10 * np.log10(num / den)
    out[~ok] = np.nan
    return out


def load_s1(cache: Path, shape: tuple[int, int], months: set[str] | None = None) -> tuple[pd.DatetimeIndex, np.ndarray, np.ndarray]:
    """S1 voi olla karkeammassa hilassa (20 m). Pilkkukohina suodatetaan alkuperäisessä hilassa
    (s1.spatial_m), minkä jälkeen kuva monistetaan S2:n 10 m:n hilaan; alueet on kohdistettu
    100 m:n hilaan, joten pikselirajat osuvat kohdalleen."""
    res10 = config.params()["grid"]["resolution"]
    spatial_m = config.params()["s1"].get("spatial_m", 0)
    times, vh, orbit = [], [], []
    for f in sorted(cache.glob("*.nc")):
        if months is not None and f.stem not in months:
            continue
        with xr.open_dataset(f) as ds:
            v = ds.vh_db.values
            fy, fx = shape[0] // v.shape[1], shape[1] // v.shape[2]
            size = int(round(spatial_m / (res10 * fy))) | 1  # pariton
            v = speckle_filter(v, size).astype(np.float16)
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


VEG = ("ndvi", "nbr", "bsi")
SNOW = ("bright", "ndsi")


def s2_score(times: pd.DatetimeIndex, idx: dict[str, np.ndarray], forest: np.ndarray) -> np.ndarray:
    prm = config.params()
    c, t = prm["change"], prm["time"]
    zkw = dict(min_obs=c["min_baseline_obs"], baseline_years=t["baseline_years"],
               min_years=t.get("baseline_min_years", 1))
    season = season_of(times)
    one = np.array(["snow"] * len(times))
    T, H, W = idx["ndvi"].shape
    out = np.full((T, H, W), np.nan, dtype=np.float16)
    for r0 in range(0, H, BLOCK):
        sl = np.s_[:, r0:r0 + BLOCK]
        snow = idx["snow"][sl]
        z = {}
        for k in VEG:  # lumettomat havainnot, pohjataso vuodenajoittain
            v = np.where(snow, np.nan, idx[k][sl].astype(np.float32))
            z[k] = zscores(v, times, season, c["min_std"][k], **zkw)
        for k in SNOW:  # lumihavainnot, yksi lumipohjataso
            v = np.where(snow, idx[k][sl].astype(np.float32), np.nan)
            z[k] = zscores(v, times, one, c["min_std"][k], **zkw)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            veg = np.nanmean(np.stack([-z["ndvi"], -z["nbr"], z["bsi"]]), axis=0)
            snw = np.nanmean(np.stack([z["bright"], z["ndsi"]]), axis=0)
        out[sl] = np.where(snow, snw, veg)
    return _normalize(out, forest)


def s1_score(times: pd.DatetimeIndex, vh: np.ndarray, orbit: np.ndarray, forest: np.ndarray) -> np.ndarray:
    prm = config.params()
    c, t, n = prm["change"], prm["time"], prm["s1"]["smooth_n"]
    group = np.array([f"{s}_{o}" for s, o in zip(season_of(times), orbit)])
    T, H, W = vh.shape
    out = np.full((T, H, W), np.nan, dtype=np.float16)
    for r0 in range(0, H, BLOCK):
        sl = np.s_[:, r0:r0 + BLOCK]
        out[sl] = -zscores(vh[sl].astype(np.float32), times, group, c["min_std"]["vh_db"],
                           c["min_baseline_obs"], t["baseline_years"], t.get("baseline_min_years", 1))
    out = _normalize(out, forest)
    # Liukuva mediaani taaksepäin (kausaalinen: hälytys voidaan antaa heti viimeisestä kuvasta).
    # Lasketaan lopusta alkuun paikallaan: indeksi i tarvitsee vain aiempia, vielä muuttamattomia arvoja.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for i in range(T - 1, -1, -1):
            out[i] = np.nanmedian(out[max(0, i - n + 1):i + 1].astype(np.float32), axis=0)
    return out


# ---------------------------------------------------------------- vahvistus

def confirm(events: list[tuple], window_days: int, shape: tuple, n_min: int = 3, ratio: float = 0.6) -> dict:
    """Vahvistus pysyvyyden perusteella, sensorikohtaisesti.

    events: aikajärjestyksessä (aika, liputus, kelvollinen[, riippumaton[, sensori]]).
      riippumaton = havainto, joka yksin kelpaa todisteeksi (lumeton S2 tai S1). Lumikuvan liputus
        voi avata ehdokkaan, mutta vahvistukseen tarvitaan ainakin yksi riippumaton liputus.
      sensori = 0 (S2) tai 1 (S1). Liputusten osuus lasketaan sensoreittain, jotta tiheä mutta
        epäherkkä S1 ei laimenna S2:n liputuksia (tai päinvastoin).
    Ehdokas vahvistuu, kun
      - jokin sensori: liputuksia >= n_min (eri päivinä) ja osuus kelvollisista >= ratio, tai
      - sensorit yhdessä: S2 >= 1 liputus ja S1 >= 2 liputusta osuudella >= ratio.
    Ehdokas hylätään, kun kaikkien sensorien osuus on pudonnut alle rajan (vähintään n_min
    havainnon jälkeen), tai ikkuna umpeutuu. Hylätyn tilalle voi avautua uusi."""
    nat = np.int32(-1)
    S = 2
    cand = np.full(shape, nat, np.int32)
    last = np.full((S,) + shape, nat, np.int32)  # sama päivä lasketaan kerran
    nf = np.zeros((S,) + shape, np.int16)
    nv = np.zeros((S,) + shape, np.int16)
    indep = np.zeros(shape, bool)
    first = np.full(shape, nat, np.int32)
    conf = np.full(shape, nat, np.int32)
    nflag = np.zeros(shape, np.int16)

    def reset(m):
        cand[m], indep[m] = nat, False
        nf[:, m], nv[:, m], last[:, m] = 0, 0, nat

    for t, f, v, *rest in events:
        strong = rest[0] if rest else True
        sn = rest[1] if len(rest) > 1 else 0
        d = np.int32((np.datetime64(t, "D") - EPOCH).astype(int))
        open_ = conf == nat
        f = f & v & open_
        nflag += f
        reset((cand != nat) & (d - cand > window_days))
        has = cand != nat
        newday = has & v & open_ & (last[sn] != d)
        nv[sn][newday] += 1
        add = newday & f
        nf[sn][add] += 1
        last[sn][add] = d
        indep |= add & strong
        good = (nf >= n_min) & (nf >= ratio * nv)
        cross = (nf[0] >= 1) & (nf[1] >= 2) & (nf[1] >= ratio * nv[1])
        ok = has & open_ & indep & (good.any(axis=0) | cross)
        first[ok], conf[ok] = cand[ok], d
        cand[ok] = nat
        fail = (nv >= n_min) & (nf < ratio * nv)
        drop = has & open_ & ~ok & (fail | (nv == 0)).all(axis=0) & fail.any(axis=0)
        reset(drop)
        start = f & (cand == nat) & open_ & ~ok
        cand[start] = d
        nf[:, start], nv[:, start], last[:, start] = 0, 0, nat
        nf[sn][start], nv[sn][start], last[sn][start] = 1, 1, d
        indep[start] = (start & strong)[start]
    return {"first": first, "confirm": conf, "nflag": nflag}


def events(t2, sc2, snow, t1, sc1, forest, s2_thr, s1_thr):
    """Havainnot aikajärjestyksessä generaattorina (liputus- ja maskitaulukot tehdään vasta
    tarvittaessa, jotta useampi vahvistuskierros ei moninkertaista muistinkäyttöä)."""
    order = [(t, 0, i) for i, t in enumerate(t2.values)]
    if sc1 is not None:
        order += [(t, 1, i) for i, t in enumerate(t1.values)]
    order.sort(key=lambda e: e[0])
    for t, sn, i in order:
        if sn == 0:
            yield t, sc2[i] > s2_thr, np.isfinite(sc2[i]) & forest, ~snow[i], 0
        else:
            yield t, sc1[i] > s1_thr, np.isfinite(sc1[i]) & forest, True, 1


def read_band(tif: Path, name: str) -> tuple[np.ndarray, object]:
    """Lue muutos.tif-kaista nimen perusteella (kaistojen järjestys voi muuttua)."""
    import rasterio

    with rasterio.open(tif) as src:
        i = list(src.descriptions).index(name) + 1
        return src.read(i), src.transform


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


def run(area_name: str, use_s1: bool = True) -> dict:
    area = config.area(area_name)
    prm = config.params()["change"]
    s2_thr, s1_thr = prm["z_threshold"], prm.get("s1_z_threshold", prm["z_threshold"])

    log.info("ladataan S2")
    t2, idx, grid = load_s2(area.cache_dir / "s2")
    forest = forest_mask(area, grid)
    log.info("S2: %d havaintoa, metsää %.0f %%", len(t2), 100 * forest.mean())
    sc2 = s2_score(t2, idx, forest)
    snow = idx["snow"]
    del idx

    sc1, t1 = None, pd.DatetimeIndex([])
    if use_s1 and any((area.cache_dir / "s1").glob("*.nc")):
        log.info("ladataan S1")
        t1, vh, orbit = load_s1(area.cache_dir / "s1", forest.shape)
        sc1 = s1_score(t1, vh, orbit, forest)
        del vh

    cw, cn, cr = prm["confirm_window_days"], prm["confirm_n"], prm.get("confirm_ratio", 0.6)
    log.info("vahvistetaan %d havainnosta", len(t2) + len(t1))
    res = confirm(events(t2, sc2, snow, t1, sc1, forest, s2_thr, s1_thr), cw, forest.shape, cn, cr)
    # Herkkä vahvistus (taso 2): matalammat kynnykset; käytetään vain tunnettujen hankkeiden vyöhykkeellä
    sens = prm.get("sensitive", {})
    res_s = confirm(events(t2, sc2, snow, t1, sc1, forest, sens.get("z_threshold", s2_thr),
                           sens.get("s1_z_threshold", s1_thr)), cw, forest.shape, cn, cr)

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
            "herkka_vahvistus_pvm": as_date(res_s["confirm"]),
        }
    tif = area.out_dir / "muutos.tif"
    write_geotiff(tif, bands, grid, area.crs)
    log.info("kirjoitettu %s", tif)

    from . import validate

    return validate.timeseries(area, grid, forest, t2, sc2, t1, sc1, res, s2_thr, s1_thr)

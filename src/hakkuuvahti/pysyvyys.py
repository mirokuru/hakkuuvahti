"""Taso B (PLAN §11): jääkö muutos pysyväksi? Avohakkuulla pintakasvillisuus palaa ensimmäisinä
kesinä, joten ensimmäisenä kesänä raivausta ja avohakkuuta ei erota (Muhos ja Kajaani 2026: NDVI
noin 0,5, avohakkuut noin 0,6). Pysyvyys näkyy vasta seuraavana kasvukautena tai paljaana maana.

Ehdot kesän (params.seasons.summer) lumettomien havaintojen mediaanista, laikuittain:
  paljas maa:         osuus >= b.bare_share pikseleistä NDVI < b.bare_ndvi ja BSI > b.bare_bsi
                      (mikä tahansa kesä muutoksen jälkeen)
  ei palautumista:    toinen kesä muutoksen jälkeen: laikun NDVI-mediaani < b.low_ndvi ja nousu
                      edellisestä kesästä < b.min_recovery
Arvioidaan vain pikselit, joiden NDVI oli muutosta edeltävänä kesänä >= b.pre_ndvi (metsää)."""
from __future__ import annotations

import warnings
from functools import lru_cache

import numpy as np
import xarray as xr

from . import config


@lru_cache(maxsize=16)
def summer(area_name: str, year: int) -> tuple[np.ndarray, np.ndarray] | None:
    """(NDVI, BSI) kesän lumettomien havaintojen mediaanina, tai None, jos kesältä ei ole kuvia."""
    from .change import _indices

    area = config.area(area_name)
    nd, bs = [], []
    for m in config.params()["seasons"]["summer"]:
        f = area.cache_dir / "s2" / f"{year}-{m:02d}.nc"
        if not f.exists():
            continue
        with xr.open_dataset(f) as ds:
            ix, snow = _indices(ds), ds.snow.values.astype(bool)
            nd.append(np.where(snow, np.nan, ix["ndvi"]))
            bs.append(np.where(snow, np.nan, ix["bsi"]))
    if not nd:
        return None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(np.concatenate(nd), 0), np.nanmedian(np.concatenate(bs), 0)


def assess(area_name: str, mask: np.ndarray, changed_day: np.ndarray, asof) -> dict | None:
    """Yhden muutoslaikun pysyvyys. Ehdot lasketaan laikun mediaanista, koska pikselikohtainen
    vuosimuutos on kohinainen. Palauttaa ensimmäisen kesän, jona ehto täyttyi, ja arvioidun
    laikun (vain ennen muutosta vihreät pikselit), tai None."""
    import pandas as pd

    b = config.params()["alerts"]["b"]
    months = config.params()["seasons"]["summer"]
    asof = pd.Timestamp(asof)
    e = pd.Timestamp("1970-01-01")
    start = e + pd.Timedelta(days=float(np.nanmin(changed_day[mask])))
    # Vain pikselit, jotka olivat vihreää metsää edellisenä kesänä ennen muutosta: metsämaskiin voi
    # kuulua jo rakennettuja kenttiä (Muhos, Vaala 2026-10-13), joiden vaihtelu näyttäisi muutokselta.
    pre = summer(area_name, start.year - 1 if start.month <= max(months) else start.year)
    if pre is None:
        return None
    with np.errstate(invalid="ignore"):
        mask = mask & (pre[0] >= b["pre_ndvi"])
    if mask.sum() * config.params()["grid"]["resolution"] ** 2 / 1e4 < b["min_ha"]:
        return None
    prev = None
    for y in range(start.year, asof.year + 1):
        if pd.Timestamp(year=y, month=min(months), day=1) <= start:
            continue  # kesä ei ole kokonaan muutoksen jälkeen
        if pd.Timestamp(year=y, month=max(months), day=1) + pd.offsets.MonthEnd(1) > asof:
            break  # kesä ei ole vielä päättynyt asof-päivänä
        s = summer(area_name, y)
        if s is None:
            prev = None
            continue
        ndvi, bsi = s[0][mask], s[1][mask]
        ok = np.isfinite(ndvi) & np.isfinite(bsi)
        if ok.mean() < 0.5:
            prev = None
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = float(np.nanmedian(ndvi))
            bare = float(((ndvi < b["bare_ndvi"]) & (bsi > b["bare_bsi"]))[ok].mean())
        stuck = prev is not None and med < b["low_ndvi"] and med - prev < b["min_recovery"]
        if bare >= b["bare_share"] or stuck:
            return {"maski": mask, "kesa": y, "paljas_osuus": bare, "ndvi": med, "ndvi_edellinen": prev,
                    "syy": "paljas" if bare >= b["bare_share"] else "ei_palautumista", "alku": start}
        prev = med
    return None


@lru_cache(maxsize=4)
def _month(area_name: str, month: str):
    """(ajat, NDVI, lumi) yhden kuukauden S2-välimuistista, tai None."""
    import pandas as pd

    from .change import _indices

    f = config.area(area_name).cache_dir / "s2" / f"{month}.nc"
    if not f.exists():
        return None
    with xr.open_dataset(f) as ds:
        return pd.DatetimeIndex(ds.time.values), _indices(ds)["ndvi"], ds.snow.values.astype(bool)


def latest_treeless(area_name: str, mask: np.ndarray, reference: np.ndarray, asof, lookback_months: int = 8,
                    min_valid: float = 0.9) -> tuple[np.ndarray, object] | None:
    """Viimeisin selkeä, lumeton S2-kuva asof-päivään mennessä, jossa >= min_valid maskin pikseleistä
    näkyy. Puuton = NDVI alle muuttumattoman metsän (reference) 10. persentiilin samana päivänä.
    Palauttaa (puuton-maski, päivä) tai None. Varovainen arvio: myöhemmin raivattu puuttuu."""
    import pandas as pd

    asof = pd.Timestamp(asof)
    for k in range(lookback_months + 1):
        m = (asof - pd.DateOffset(months=k)).strftime("%Y-%m")
        got = _month(area_name, m)
        if got is None:
            continue
        times, ndvi, snow = got
        for i in sorted(range(len(times)), key=lambda i: times[i], reverse=True):
            if times[i] > asof:
                continue
            nd = np.where(snow[i], np.nan, ndvi[i])
            if np.isfinite(nd[mask]).mean() < min_valid or not np.isfinite(nd[reference]).any():
                continue
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                p10 = np.nanpercentile(nd[reference], 10)
                return mask & (nd < p10), times[i]
    return None

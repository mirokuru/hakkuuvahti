"""Pohjataso: pikselikohtainen mediaani ja robusti hajonta vuodenajoittain (PLAN §3).

Jokaiselle analysoitavalle vuodelle Y pohjataso lasketaan saman vuodenajan havainnoista
vuosilta [Y - baseline_years, Y - 1]. Näin pohjatasoon ei vuoda itse muutosta, ja se seuraa
hitaita muutoksia (metsän kasvu, aiemmat hakkuut)."""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from . import config


def season_of(times: pd.DatetimeIndex) -> np.ndarray:
    """Kuukausi -> vuodenaika (params.seasons). S2:n kaamoskuukaudet ('dark') jätetään jo haussa
    pois, mutta S1 käyttää niitäkin omana vuodenaikanaan."""
    lut = {m: name for name, months in config.params()["seasons"].items() for m in months}
    return np.array([lut[m] for m in times.month])


def robust_stats(stack: np.ndarray, min_std: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """stack: (n, ...) -> mediaani, 1.4826*MAD (alarajalla), havaintojen määrä."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # kokonaan NaN-pikselit
        med = np.nanmedian(stack, axis=0)
        mad = np.nanmedian(np.abs(stack - med), axis=0)
    n = np.isfinite(stack).sum(axis=0)
    std = np.maximum(1.4826 * mad, min_std)
    return med, std, n


def zscores(values: np.ndarray, times: pd.DatetimeIndex, group: np.ndarray, min_std: float,
            min_obs: int, baseline_years: int, min_years: int = 1) -> np.ndarray:
    """values: (T, ...) -> z-pistemäärät (T, ...). Pohjataso ryhmittäin (vuodenaika, tai S1:llä
    vuodenaika + rata) ja vuosittain. NaN, jos pohjatasossa on liian vähän havaintoja."""
    z = np.full(values.shape, np.nan, dtype=np.float32)
    years = times.year.values
    for g in np.unique(group):
        in_g = group == g
        for y in np.unique(years[in_g]):
            target = in_g & (years == y)
            base = in_g & (years < y) & (years >= y - baseline_years)
            if base.sum() < min_obs or len(np.unique(years[base])) < min_years:
                continue
            med, std, n = robust_stats(values[base], min_std)
            zz = (values[target] - med) / std
            zz[:, n < min_obs] = np.nan
            z[target] = zz
    return z


def year_stats(values: np.ndarray, times: pd.DatetimeIndex, group: np.ndarray, min_std: float,
               min_obs: int, baseline_years: int, year: int, min_years: int = 1) -> dict:
    """Vuoden `year` pohjataso ryhmittäin, myös ryhmille, joilla ei vielä ole havaintoja sinä vuonna.
    {ryhmä: (mediaani, hajonta)}; mediaani on NaN, jos havaintoja on alle min_obs (kuten zscores)."""
    out = {}
    years = times.year.values
    for g in np.unique(group):
        base = (group == g) & (years < year) & (years >= year - baseline_years)
        if base.sum() < min_obs or len(np.unique(years[base])) < min_years:
            continue
        med, std, n = robust_stats(values[base], min_std)
        out[g] = (np.where(n < min_obs, np.nan, med).astype(np.float32), std.astype(np.float32))
    return out


def apply_stats(values: np.ndarray, group: np.ndarray, stats: dict) -> np.ndarray:
    """z-pistemäärät tallennetusta pohjatasosta (year_stats). Sama tulos kuin zscores saman vuoden havainnoille."""
    z = np.full(values.shape, np.nan, dtype=np.float32)
    for g in np.unique(group):
        if g in stats:
            med, std = stats[g]
            z[group == g] = (values[group == g] - med) / std
    return z

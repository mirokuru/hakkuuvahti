"""Validointi (PLAN §7): milloin tunnettu raivaus näkyy ensimmäisen kerran, ja montako
liputusta syntyy metsässä, jolle ei ole ilmoitusta (väärät hälytykset tai kiinnostavat havainnot).

Vertailualue rakennetaan metsänkäyttöilmoituksista. Ilmoitukset ovat tässä vain mittatikku,
eivät osa tunnistusta (PLAN #2)."""
from __future__ import annotations

import json
import logging
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio import features
from rasterio.transform import from_origin

from . import config

log = logging.getLogger(__name__)
EPOCH = np.datetime64("1970-01-01", "D")


def _raster(geoms, grid: dict) -> np.ndarray:
    res = config.params()["grid"]["resolution"]
    tr = from_origin(grid["x"][0] - res / 2, grid["y"][0] + res / 2, res, res)
    shape = (len(grid["y"]), len(grid["x"]))
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return np.zeros(shape, bool)
    return features.rasterize(((g, 1) for g in geoms), out_shape=shape, transform=tr).astype(bool)


def reference_masks(area: config.Area, grid: dict, forest: np.ndarray) -> tuple[np.ndarray, np.ndarray, gpd.GeoDataFrame]:
    v = area.meta.get("validation", {})
    decl = gpd.read_file(area.cache_dir / "ref.gpkg", layer="metsankayttoilmoitukset")
    decl["DECLARATIONARRIVALDATE"] = pd.to_datetime(decl["DECLARATIONARRIVALDATE"], utc=True)
    sel = decl[(decl.CUTTINGPURPOSE == v.get("cutting_purpose", 5))
               & (decl.DECLARATIONARRIVALDATE >= pd.Timestamp(str(v.get("declarations_from", "2026-01-01")), tz="UTC"))]
    per = sel.dissolve("FORESTUSEDECLARATIONNUMBER", aggfunc={"AREA": "sum", "DECLARATIONARRIVALDATE": "first"})
    per = per[per.AREA >= v.get("min_declaration_ha", 20)]
    site = _raster(per.geometry, grid) & forest
    # Kontrolli: metsä, jolle ei ole mitään ilmoitusta tarkastelujaksolla (+50 m puskuri)
    any_decl = _raster(decl.geometry.buffer(50), grid)
    control = forest & ~any_decl & ~_raster(per.geometry.buffer(200), grid)
    return site, control, per


def timeseries(area: config.Area, grid, forest, t2, sc2, t1, sc1, res, s2_thr, s1_thr) -> dict:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    px_ha = config.params()["grid"]["resolution"] ** 2 / 1e4
    site, control, per = reference_masks(area, grid, forest)
    log.info("vertailualue %.0f ha (%d ilmoitusta), kontrollimetsä %.0f ha",
             site.sum() * px_ha, len(per), control.sum() * px_ha)

    def frac(score, mask, thr):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            s = score[:, mask].astype(np.float32)
            valid = np.isfinite(s).sum(1)
            f = np.where(valid > 0.3 * mask.sum(), (s > thr).sum(1) / np.maximum(valid, 1), np.nan)
            med = np.where(valid > 0.3 * mask.sum(), np.nanmedian(s, axis=1), np.nan)
        return f, med

    plot_series = sc2 is not None  # inkrementaalisessa ajossa koko sarjan pistemääriä ei ole muistissa
    if plot_series:
        f2s, m2s = frac(sc2, site, s2_thr)
        f2c, m2c = frac(sc2, control, s2_thr)
        has_s1 = sc1 is not None and len(t1)
        if has_s1:
            f1s, m1s = frac(sc1, site, s1_thr)
            f1c, m1c = frac(sc1, control, s1_thr)

    # Kumulatiivinen vahvistettu pinta-ala päivittäin
    conf = res["confirm"]
    days = np.arange(conf[conf >= 0].min() if (conf >= 0).any() else 0, (np.datetime64("today") - EPOCH).astype(int) + 1)
    def cum(mask):
        c = np.sort(conf[mask & (conf >= 0)])
        return np.searchsorted(c, days, side="right") * px_ha
    cum_site, cum_ctrl = cum(site), cum(control)
    dates = EPOCH + days.astype("timedelta64[D]")

    def first_reach(ha):
        i = np.argmax(cum_site >= ha)
        return str(dates[i]) if cum_site[-1] >= ha else None

    # Raportoidaan ensimmäinen päivä, jolloin vahvistettua muutosta on >= X ha
    start = str(area.meta.get("known_event", {}).get("start", ""))
    summary = {
        "vertailualue_ha": round(float(site.sum() * px_ha), 1),
        "kontrollimetsa_ha": round(float(control.sum() * px_ha), 1),
        "vahvistettu_vertailualueella_ha": round(float(cum_site[-1]), 1),
        "vahvistettu_osuus_vertailualueesta": round(float(cum_site[-1] / max(site.sum() * px_ha, 1e-9)), 3),
        "ensimmainen_5ha": first_reach(5),
        "ensimmainen_50ha (A-taso)": first_reach(50),
        "tunnettu_alku": start,
    }
    # Kontrollimetsän vahvistetut liputukset vuosittain = väärät hälytykset tai ilmoittamaton muutos
    cy = pd.Series(EPOCH + conf[control & (conf >= 0)].astype("timedelta64[D]")).dt.year.value_counts().sort_index()
    summary["kontrolli_vahvistettu_ha_per_vuosi"] = {int(k): round(float(v * px_ha), 1) for k, v in cy.items()}
    if start and summary["ensimmainen_50ha (A-taso)"]:
        summary["viive_A_paivaa"] = int((np.datetime64(summary["ensimmainen_50ha (A-taso)"]) - np.datetime64(start)).astype(int))

    # --- kuva
    if plot_series:
        fig, ax = plt.subplots(4, 1, figsize=(13, 14), sharex=True)
        ax[0].plot(t2, m2s, ".-", c="tab:red", label="S2, vertailualue (mediaani)")
        ax[0].plot(t2, m2c, ".-", c="0.6", label="S2, kontrollimetsä")
        ax[0].axhline(s2_thr, ls=":", c="k")
        ax[0].set_ylabel("S2 muutospistemäärä (z)")
        if has_s1:
            ax[1].plot(t1, m1s, ".-", c="tab:blue", label="S1 VH, vertailualue")
            ax[1].plot(t1, m1c, ".-", c="0.6", label="S1 VH, kontrollimetsä")
            ax[1].axhline(s1_thr, ls=":", c="k")
        ax[1].set_ylabel("S1 muutospistemäärä (−z VH)")
        ax[2].plot(t2, 100 * f2s, ".", c="tab:red", label="S2 vertailualue")
        ax[2].plot(t2, 100 * f2c, ".", c="0.6", label="S2 kontrolli")
        if has_s1:
            ax[2].plot(t1, 100 * f1s, "x", c="tab:blue", label="S1 vertailualue")
            ax[2].plot(t1, 100 * f1c, "x", c="0.4", label="S1 kontrolli")
        ax[2].set_ylabel("liputettu %")
        ax[3].plot(dates, cum_site, c="tab:red", label="vertailualue")
        ax[3].plot(dates, cum_ctrl, c="0.4", label="kontrollimetsä (ilman ilmoitusta)")
        ax[3].axhline(50, ls=":", c="k")
        ax[3].set_ylabel("vahvistettu muutos, ha (kumul.)")
        for a in ax:
            a.legend(loc="upper left", fontsize=8)
            a.grid(alpha=0.3)
            if start:
                a.axvline(np.datetime64(start), c="tab:green", ls="--")
            for i, r in per.iterrows():
                a.axvline(r.DECLARATIONARRIVALDATE.tz_localize(None), c="tab:orange", alpha=0.4, lw=0.8)
        ax[0].set_title(f"{area.name}: muutostunnistus. Vihreä = tunnettu alku, oranssi = ilmoitusten saapumispäivät")
        fig.tight_layout()
        png = area.out_dir / "aikasarja.png"
        fig.savefig(png, dpi=110)
        plt.close(fig)

    # Kartta: vahvistuspäivä
    fig, a = plt.subplots(figsize=(10, 10))
    cd = np.where(conf >= 0, conf, np.nan).astype(float)
    ext = (grid["x"][0], grid["x"][-1], grid["y"][-1], grid["y"][0])
    a.imshow(np.where(forest, 1, np.nan), extent=ext, cmap="Greens", vmin=0, vmax=3, interpolation="nearest")
    lo = (np.datetime64(start or "2025-01-01") - np.timedelta64(365, "D") - EPOCH).astype(int)
    im = a.imshow(np.where(cd >= lo, cd, np.nan), extent=ext, cmap="plasma", interpolation="nearest")
    per.boundary.plot(ax=a, color="cyan", lw=0.8)
    cb = fig.colorbar(im, ax=a, shrink=0.7)
    ticks = cb.get_ticks()
    cb.set_ticks(ticks, labels=[str(EPOCH + np.timedelta64(int(t), "D")) for t in ticks])
    a.set_title(f"{area.name}: vahvistetun muutoksen päivämäärä (syaani = vertailuilmoitukset)")
    fig.tight_layout()
    fig.savefig(area.out_dir / "muutoskartta.png", dpi=110)
    plt.close(fig)

    (area.out_dir / "validointi.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    log.info("validointi: %s", json.dumps(summary, ensure_ascii=False))
    return summary

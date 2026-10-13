"""Muutos viranomaisen keskeytyskehotuksen tai -määräyksen jälkeen (PLAN §13).

Keskeytykset kirjataan käsin tiedostoon config/keskeytykset.yaml (päivämäärä, viranomainen, lähde).
Hankevyöhykkeen metsää, joka oli vielä metsää keskeytyksen alkaessa, verrataan ennen ja jälkeen:

  S2  viimeisin selkeä kuva ennen keskeytystä vs. jokainen selkeä kuva sen jälkeen. NDVI:n lasku,
      josta on vähennetty vuodenajan vaihtelu (kontrollimetsän mediaani); laikut >= min_patch_ha.
  S1  VH-takaisinsironta, ratakohtainen mediaani ennen (s1_pre_days) vs. kaikki ylilennot jälkeen.
      Toimii pilvisellä säällä. Kontrollimetsän mediaanimuutos vähennetään (syksyllä koko maisema
      laskee 0,5 dB). Raivauksen VH-lasku on kesällä noin 1 dB (Muhos 6/2026: mediaani -1,2 dB, vakaa
      metsä -0,3 dB), joten tutka näkee vain osan raivatusta alasta (Muhos 6/2026 kahden viikon
      jaksoilla 5-13 %): se on merkki muutoksesta, ei pinta-alan arvio. Ratkaisee ala verrattuna
      kontrollimetsään (metsä yli 1 km vyöhykkeen ulkopuolella, skaalattuna vyöhykkeen metsäalaan).

Tila: muutosta | ei_nakyvaa_muutosta (luotettava S2-kuva tai herkkyystestin läpäissyt S1) | epavarma |
ei_aineistoa. Tulos on havainto, ei väite: kymmenen metrin tarkkuudella ei näe koneita, murskausta tai pieniä
maansiirtoja, eikä se kerro, kuka muutoksen teki."""
from __future__ import annotations

import logging
import warnings
from datetime import date

import numpy as np
import pandas as pd
import yaml

from . import alerts, config

log = logging.getLogger(__name__)
E = pd.Timestamp("1970-01-01")


def orders(area_name: str) -> list[dict]:
    f = config.CONFIG_DIR / "keskeytykset.yaml"
    if not f.exists():
        return []
    data = yaml.safe_load(f.read_text()) or {}
    return [dict(o, pvm=str(o["pvm"]), maaraaika=str(o["maaraaika"]) if o.get("maaraaika") else None)
            for o in data.get("keskeytykset", {}).get(area_name, [])]


def _patches(mask: np.ndarray, px: float, min_ha: float) -> np.ndarray:
    from scipy import ndimage

    m = ndimage.binary_opening(mask)
    lab, n = ndimage.label(m)
    if not n:
        return m
    size = ndimage.sum(m, lab, range(1, n + 1)) * px
    return np.isin(lab, np.flatnonzero(size >= min_ha) + 1)


def compare(drop: np.ndarray, zone: np.ndarray, ctrl: np.ndarray, px: float, min_ha: float) -> dict:
    """Laskun ala vyöhykkeellä ja kontrollimetsässä skaalattuna vyöhykkeen vertailtavaan alaan."""
    hit = _patches(drop & (zone | ctrl), px, min_ha)
    z_ok, c_ok = int(zone.sum()), int(ctrl.sum())
    z = float((hit & zone).sum() * px)
    c = float((hit & ctrl).sum() / c_ok * z_ok * px) if c_ok else float("nan")
    return {"vyohyke_ha": round(z, 1), "kontrolli_ha": round(c, 1), "vertailtavissa_ha": round(z_ok * px)}


def significant(r: dict, k: dict) -> bool:
    c = r["kontrolli_ha"] if np.isfinite(r["kontrolli_ha"]) else 0
    return r["vyohyke_ha"] >= k["min_ha"] and r["vyohyke_ha"] >= k["ctrl_factor"] * c + k["min_ha"] / 2


def _ndvi(d) -> np.ndarray:
    n, r = d.nir.values.astype(np.float32), d.red.values.astype(np.float32)
    with np.errstate(divide="ignore", invalid="ignore"):
        return (n - r) / (n + r)


def _months(t0: pd.Timestamp, back_days: int, until: pd.Timestamp) -> set[str]:
    return {str(m) for m in pd.period_range(t0 - pd.Timedelta(days=back_days), until, freq="M")}


def s2_after(area, t0, forest_ok, zone, ctrl, k, until) -> dict:
    import xarray as xr

    px = config.params()["grid"]["resolution"] ** 2 / 1e4
    files = [area.cache_dir / "s2" / f"{m}.nc" for m in sorted(_months(t0, k["s2_ref_days"], until))]
    imgs = []
    for f in files:
        if not f.exists():
            continue
        with xr.open_dataset(f) as ds:
            for i in range(ds.sizes["time"]):
                d = ds.isel(time=i).load()
                t = pd.Timestamp(d.time.values)
                snow = d.snow.values.astype(bool)
                nd = _ndvi(d)
                nd[snow] = np.nan
                cov = float(np.isfinite(nd[zone]).mean()) if zone.any() else 0
                imgs.append((t, nd, cov, d))
    before = [x for x in imgs if t0 - pd.Timedelta(days=k["s2_ref_days"]) <= x[0] < t0 and x[2] >= k["s2_min_cover"]]
    after = [x for x in imgs if t0 <= x[0] <= until and x[2] >= k["s2_min_cover"]]
    out = {"vertailukuva": None, "kuvat": [], "muutosta": False}
    if not before:
        return out
    tr, ref, _, dref = max(before, key=lambda x: (x[2] >= 0.95, x[0]))
    out["vertailukuva"] = str(tr.date())
    for t, nd, cov, _ in after:
        with warnings.catch_warnings(), np.errstate(invalid="ignore"):
            warnings.simplefilter("ignore", RuntimeWarning)
            ok = np.isfinite(ref) & np.isfinite(nd) & (ref >= k["s2_pre_ndvi"]) & forest_ok
            shift = float(np.nanmedian((nd - ref)[ok & ctrl]))
            drop = ok & (nd - ref - shift < -k["s2_drop"])
        r = compare(drop, ok & zone, ok & ctrl, px, k["min_patch_ha"])
        # Luotettava kuva: lähes koko vyöhyke näkyy, eikä kontrollimetsässä ole utuun viittaavaa "laskua"
        reliable = cov >= 0.95 and (not np.isfinite(r["kontrolli_ha"]) or r["kontrolli_ha"] < k["min_ha"])
        r.update(pvm=str(t.date()), peitto=round(cov, 2), luotettava=bool(reliable), muutosta=significant(r, k))
        out["kuvat"].append(r)
    out["muutosta"] = any(r["muutosta"] for r in out["kuvat"])
    out["_ref"] = (tr, dref)
    out["_last"] = (after[-1][0], after[-1][3]) if after else None
    return out


def _s1_diff(area, t0, until, k, shape):
    """Ratakohtaisten VH-mediaanien erotus (jälkeen - ennen), keskiarvo radoista."""
    from .change import load_s1

    t, vh, orbit = load_s1(area.cache_dir / "s1", shape, _months(t0, k["s1_pre_days"], until))
    pre = (t < t0) & (t >= t0 - pd.Timedelta(days=k["s1_pre_days"]))
    post = (t >= t0) & (t <= until)
    diffs, n_after = [], 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for o in np.unique(orbit):
            sel = orbit == o
            if (pre & sel).sum() >= 2 and (post & sel).sum() >= 1:
                diffs.append(np.nanmedian(vh[post & sel].astype(np.float32), 0)
                             - np.nanmedian(vh[pre & sel].astype(np.float32), 0))
                n_after += int((post & sel).sum())
        d = np.nanmean(diffs, 0) if diffs else None
    return d, int(pre.sum()), n_after, (str(t[post].max().date()) if post.any() else None)


def _s1_drop(d, ok, ctrl, k):
    # Vuodenaikakorjaus: kosteus, lehtien putoaminen ja routa muuttavat VH:ta koko maisemassa
    shift = float(np.nanmedian(d[ok & ctrl])) if (ok & ctrl).any() else 0.0
    with np.errstate(invalid="ignore"):
        return ok & (d - shift < -k["s1_drop_db"]), shift


def s1_after(area, t0, forest_ok, zone, ctrl, k, until) -> dict:
    px = config.params()["grid"]["resolution"] ** 2 / 1e4
    if not (area.cache_dir / "s1").exists():
        return {"ylilennot_ennen": 0, "ylilennot_jalkeen": 0, "muutosta": False}
    d, n_pre, n_after, last = _s1_diff(area, t0, until, k, zone.shape)
    out = {"ylilennot_ennen": n_pre, "ylilennot_jalkeen": n_after, "viimeisin": last, "muutosta": False}
    if d is None or n_after < k["s1_min_after"]:
        return out
    ok = np.isfinite(d) & forest_ok
    drop, shift = _s1_drop(d, ok, ctrl, k)
    out["vuodenaikakorjaus_db"] = round(shift, 2)
    out.update(compare(drop, ok & zone, ok & ctrl, px, k["s1_min_patch_ha"]))
    out["muutosta"] = significant(out, k)
    return out


def s1_sensitivity(area, t0, forest, first, conf, zone, ctrl, k) -> dict | None:
    """Olisiko tutka nähnyt saman vyöhykkeen aiemman, vahvistetun raivauksen? Valitaan lumettomalta
    kaudelta (touko-lokakuu, 15 kk ennen keskeytystä) kolmen viikon jakso, jolla vahvistettua muutosta alkoi
    eniten, ja lasketaan, kuinka suuri osa sen pikseleistä ylittää S1-kynnyksen verrattuna kontrollimetsään.
    Kajaanissa kesän 2026 raivaukset eivät näkyneet tutkassa (VH:n mediaanimuutos -0,1 dB), Muhoksella näkyivät."""
    px = config.params()["grid"]["resolution"] ** 2 / 1e4
    w = pd.Timedelta(days=k["s1_test_days"])
    best = None
    with np.errstate(invalid="ignore"):
        for s in pd.date_range(t0 - pd.DateOffset(months=15), t0 - w - pd.Timedelta(days=7), freq="7D"):
            if s.month < 5 or (s + w).month > 10:
                continue
            a, b = (s - E).days, (s + w - E).days
            truth = zone & (forest > 0) & np.isfinite(conf) & (first >= a) & (first < b - 7)
            if best is None or truth.sum() > best[1].sum():
                best = (s, truth)
    if best is None or best[1].sum() * px < k["s1_test_min_ha"]:
        return None
    s, truth = best
    d, _, n_after, _ = _s1_diff(area, s, s + w, k, zone.shape)
    if d is None:
        return None
    with np.errstate(invalid="ignore"):
        ok = np.isfinite(d) & (forest > 0) & ~(conf < (s - E).days)
    drop, _ = _s1_drop(d, ok, ctrl, k)
    t_share = float(drop[truth & ok].mean()) if (truth & ok).any() else 0.0
    c_share = float(drop[ok & ctrl].mean()) if (ok & ctrl).any() else 0.0
    return {"jakso": [str(s.date()), str((s + w).date())], "raivattu_ha": round(float(truth.sum() * px)),
            "havaittu_osuus": round(t_share, 3), "kontrolli_osuus": round(c_share, 3),
            "riittava": t_share >= k["s1_test_min_share"] and t_share >= k["ctrl_factor"] * c_share}


def _jpeg(area, d, bounds, name) -> str:
    from PIL import Image

    x0, y0, x1, y1 = bounds
    c = d.sel(x=slice(x0, x1), y=slice(y1, y0))
    rgb = np.stack([c[b].values for b in ("red", "green", "blue")], -1).astype(np.float32)
    img = Image.fromarray((np.clip(np.nan_to_num(rgb) / 0.15, 0, 1) * 255).astype(np.uint8))
    img = img.resize((520, max(1, round(520 * img.height / img.width))), Image.LANCZOS)
    img.save(area.out_dir / name, quality=82)
    return name


def assess(area_name: str, zone_geom=None, until: str | None = None) -> list[dict]:
    """Kunkin keskeytyksen jälkeiset havainnot. Palauttaa listan (tyhjä, jos keskeytyksiä ei ole kirjattu)."""
    from rasterio import features

    from .change import read_band

    os_ = orders(area_name)
    if not os_:
        return []
    area = config.area(area_name)
    k = config.params()["keskeytys"]
    p = config.params()["alerts"]
    if zone_geom is None:
        zone_geom = alerts.project_zone(area, alerts.declarations(area), alerts.projects_for(area), p, str(date.today()))
    tif = area.out_dir / "muutos.tif"
    forest, tr = read_band(tif, "metsa")
    conf, _ = read_band(tif, "vahvistus_pvm")
    first, _ = read_band(tif, "ensimmainen_pvm")
    zone = features.rasterize([(zone_geom, 1)], out_shape=forest.shape, transform=tr).astype(bool)
    near = features.rasterize([(zone_geom.buffer(k["ctrl_gap_m"]), 1)], out_shape=forest.shape, transform=tr).astype(bool)
    out = []
    for o in os_:
        t0 = pd.Timestamp(o["pvm"])
        # Metsää vielä keskeytyksen alkaessa: metsämaskissa eikä vahvistettua muutosta ennen sitä
        with np.errstate(invalid="ignore"):
            forest_ok = (forest > 0) & ~(conf < (t0 - E).days)
        end = pd.Timestamp(until or date.today()) + pd.Timedelta(days=1)
        s2 = s2_after(area, t0, forest_ok, zone, ~near, k, end)
        s1 = s1_after(area, t0, forest_ok, zone, ~near, k, end)
        s1["herkkyys"] = s1_sensitivity(area, t0, forest, first, conf, zone, ~near, k)
        s1_ok = bool(s1["herkkyys"] and s1["herkkyys"]["riittava"])
        kuvat = {}
        if s2.get("_ref") and s2.get("_last"):
            b = zone_geom.buffer(300).bounds
            (tr_, dr), (tl, dl) = s2["_ref"], s2["_last"]
            kuvat["keskeytys_ennen"] = {"tiedosto": _jpeg(area, dr, b, "keskeytys_ennen.jpg"),
                                        "kuvaus": f"{tr_.day}.{tr_.month}.{tr_.year} (ennen keskeytystä)"}
            kuvat["keskeytys_jalkeen"] = {"tiedosto": _jpeg(area, dl, b, "keskeytys_jalkeen.jpg"),
                                          "kuvaus": f"{tl.day}.{tl.month}.{tl.year} (uusin kuva keskeytyksen jälkeen"
                                                     + ("; mustat alueet ovat pilviä tai niiden varjoja)" if s2["kuvat"][-1]["peitto"] < 0.99 else ")")}
        s2 = {a: v for a, v in s2.items() if not a.startswith("_")}
        if s2["muutosta"] or s1["muutosta"]:
            tila = "muutosta"
        elif any(r["luotettava"] for r in s2["kuvat"]) or (s1_ok and s1.get("vertailtavissa_ha")):
            tila = "ei_nakyvaa_muutosta"
        elif s2["kuvat"] or s1.get("vertailtavissa_ha"):
            tila = "epavarma"
        else:
            tila = "ei_aineistoa"
        out.append({**o, "tila": tila, "s2": s2, "s1": s1, "kuvat": kuvat, "laskettu": str(date.today())})
        log.info("%s: keskeytys %s -> %s (S2 %d kuvaa, S1 %d ylilentoa)", area_name, o["pvm"], tila,
                 len(s2["kuvat"]), s1["ylilennot_jalkeen"])
    return out

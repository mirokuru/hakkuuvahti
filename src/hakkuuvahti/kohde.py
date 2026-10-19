"""Kohdenäkymän aineisto yhdelle alueelle (PLAN §13): aikajana, kertymä ja kuvat hälytyslistasivulle.

out/<alue>/kohde.json ja kuvat (JPEG) samaan kansioon:
  aikajana   milloin kukin hälytys olisi syntynyt ajettaessa työkalua kahden viikon välein (takautuvasti)
  sarja      vahvistettu muutos hankevyöhykkeellä viikoittain (tavallinen ja herkkä vahvistus) sekä
             kontrollimetsä (metsä vyöhykkeen ulkopuolella) skaalattuna vyöhykkeen metsäalaan
  kuvat      Sentinel-2 ennen (muutosta edeltänyt kesä) ja jälkeen (uusin selkeä kuva), muutoskartta

Kiinteistö- tai omistajatietoja ei käytetä."""
from __future__ import annotations

import json
import logging
import warnings
from datetime import date

import numpy as np
import pandas as pd

from . import alerts, config

log = logging.getLogger(__name__)
START = "2025-01-01"
IMG_PX = 520  # kuvien leveys


def _zone(area, decl, projects, p):
    from shapely.geometry import box

    zone = alerts.project_zone(area, decl, projects, p, str(date.today()))
    return zone if zone is not None and not zone.is_empty else box(*area.bbox)


def series(area, zone) -> dict:
    from rasterio import features

    from .change import read_band

    tif = area.out_dir / "muutos.tif"
    conf, tr = read_band(tif, "vahvistus_pvm")
    sens, _ = read_band(tif, "herkka_vahvistus_pvm")
    forest, _ = read_band(tif, "metsa")
    p = config.params()["alerts"]
    inz = features.rasterize([(zone, 1)], out_shape=conf.shape, transform=tr).astype(bool)
    near = features.rasterize([(zone.buffer(p["zone_buffer_m"]), 1)], out_shape=conf.shape, transform=tr).astype(bool)
    ctrl = (forest > 0) & ~near
    px = config.params()["grid"]["resolution"] ** 2 / 1e4
    zone_forest_ha = float(((forest > 0) & inz).sum() * px)
    ctrl_ha = float(ctrl.sum() * px)
    e = pd.Timestamp("1970-01-01")
    weeks = pd.date_range(START, date.today(), freq="7D")
    days = np.array([(w - e).days for w in weeks])

    def cum(a, mask):
        v = np.sort(a[mask & np.isfinite(a)])
        return (np.searchsorted(v, days, side="right") * px).round(1).tolist()

    scale = zone_forest_ha / ctrl_ha if ctrl_ha else 0
    return {"viikot": [str(w.date()) for w in weeks], "vyohyke": cum(conf, inz), "vyohyke_herkka": cum(sens, inz),
            "kontrolli_skaalattu": [round(v * scale, 1) for v in cum(conf, ctrl)],
            "vyohyke_metsaa_ha": round(zone_forest_ha), "kontrollimetsaa_ha": round(ctrl_ha)}


def _rgb(ds_list) -> np.ndarray:
    """Lumettomien, pilvettömien havaintojen mediaani RGB:nä (0-1)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        stack = np.concatenate(ds_list)
        return np.clip(np.nanmedian(stack, 0) / 0.15, 0, 1)


def images(area, zone, first_change) -> dict:
    """Ennen- ja jälkeen-kuvat vyöhykkeen ympäriltä (JPEG) sekä muutoskartta pienennettynä."""
    import xarray as xr
    from PIL import Image

    x0, y0, x1, y1 = zone.buffer(500).bounds
    s2 = area.cache_dir / "s2"

    def crop(f):
        with xr.open_dataset(f) as ds:
            d = ds.sel(x=slice(x0, x1), y=slice(y1, y0))
            rgb = np.stack([d[k].values for k in ("red", "green", "blue")], -1).astype(np.float32)
            snow = d.snow.values.astype(bool)
            rgb[snow] = np.nan
            return rgb, pd.DatetimeIndex(d.time.values)

    out = {}
    before_year = (first_change.year - 1) if first_change is not None else date.today().year - 2
    parts = [crop(f)[0] for m in (6, 7, 8) if (f := s2 / f"{before_year}-{m:02d}.nc").exists()]
    if parts:
        out["ennen"] = (_rgb(parts), f"kesä {before_year}, mediaani")
    # Uusin selkeä kuva: >= 90 % alueesta näkyy
    for f in sorted(s2.glob("*.nc"), reverse=True)[:6]:
        rgb, times = crop(f)
        ok = np.isfinite(rgb[..., 0]).mean(axis=(1, 2))
        good = [i for i in np.argsort(times)[::-1] if ok[i] >= 0.9]
        if good:
            i = good[0]
            out["jalkeen"] = (np.clip(rgb[i] / 0.15, 0, 1), f"{times[i].day}.{times[i].month}.{times[i].year}")
            break
    files = {}
    for k, (arr, label) in out.items():
        img = Image.fromarray((np.nan_to_num(arr) * 255).astype(np.uint8))
        img = img.resize((IMG_PX, max(1, round(IMG_PX * img.height / img.width))), Image.LANCZOS)
        path = area.out_dir / f"kohde_{k}.jpg"
        img.save(path, quality=82)
        files[k] = {"tiedosto": path.name, "kuvaus": label}
    mk = area.out_dir / "muutoskartta.png"
    if mk.exists():
        img = Image.open(mk).convert("RGB")
        img.thumbnail((760, 760), Image.LANCZOS)
        img.save(area.out_dir / "kohde_muutoskartta.jpg", quality=80)
        files["muutoskartta"] = {"tiedosto": "kohde_muutoskartta.jpg",
                                 "kuvaus": "Vahvistetun muutoksen päivämäärä tarkastelualueella"}
    return files


STEP_DAYS = 14
TIMELINE_VERSION = 1


def _timeline_key(area) -> str:
    """Aikajanan välimuisti on voimassa, kun parametrit ja alueen määrittely ovat ennallaan."""
    import hashlib

    h = hashlib.sha256(f"{TIMELINE_VERSION}|{START}|{STEP_DAYS}|".encode())
    h.update((config.CONFIG_DIR / "params.yaml").read_bytes())
    h.update(json.dumps(config.all_areas()[area.name], sort_keys=True, default=str).encode())
    return h.hexdigest()


def timeline(area_name: str, full: bool = False) -> list[dict]:
    """Takautuvat ajot kahden viikon välein. Askeleet ennen muutosanalyysin tarkistuspistettä
    (change._checkpoint) eivät muutu, joten niiden tulos luetaan välimuistista (out/<alue>/aikajana_tila.json)
    ja vain sen jälkeiset askeleet lasketaan. Täysi muutosanalyysi poistaa välimuistin."""
    from .change import _checkpoint

    area = config.area(area_name)
    today = pd.Timestamp(date.today())
    steps = pd.date_range(START, today, freq=f"{STEP_DAYS}D")
    cutoff = str(_checkpoint(today).start_time.date())
    cache = area.out_dir / "aikajana_tila.json"
    key = _timeline_key(area)
    first, done = {}, None
    if not full and cache.exists():
        c = json.loads(cache.read_text())
        if c["avain"] == key:
            first, done = {k: tuple(v) for k, v in c["first"].items()}, c["valmis_asti"]
    todo = steps if done is None else steps[steps >= pd.Timestamp(done)]
    log.info("%s: aikajana, %d/%d askelta lasketaan", area_name, len(todo), len(steps))
    first = alerts.backtest_steps(area_name, todo, first)
    keep = {k: v for k, v in first.items() if v[0] < cutoff}
    cache.write_text(json.dumps({"avain": key, "valmis_asti": cutoff, "first": keep}, ensure_ascii=False))
    df = alerts.backtest_frame(first)
    if df.empty:
        return []
    return [{"pvm": r.ensimmainen_ajo, "tapahtuma": r.tapahtuma, "taso": int(r.taso), "tyyppi": r.tyyppi,
             "lahde": r.lahde, "otsikko": r.otsikko, "prioriteetti": r.prioriteetti} for r in df.itertuples()]


def run(area_name: str) -> dict:
    from pyproj import Transformer

    area = config.area(area_name)
    p = config.params()["alerts"]
    projects = alerts.projects_for(area)
    decl = alerts.declarations(area)
    zone = _zone(area, decl, projects, p)
    tl = timeline(area_name)
    sr = series(area, zone)
    e = pd.Timestamp("1970-01-01")
    from .change import read_band

    conf, _ = read_band(area.out_dir / "muutos.tif", "vahvistus_pvm")
    from rasterio import features

    _, tr = read_band(area.out_dir / "muutos.tif", "metsa")
    inz = features.rasterize([(zone, 1)], out_shape=conf.shape, transform=tr).astype(bool)
    v = conf[inz & np.isfinite(conf)]
    # Ensimmäinen merkittävä muutos vyöhykkeellä: 5 ha:n kohdalla (yksittäiset pikselit ovat kohinaa)
    first = None
    if v.size * config.params()["grid"]["resolution"] ** 2 / 1e4 >= 5:
        k = int(5e4 / config.params()["grid"]["resolution"] ** 2)
        first = e + pd.Timedelta(days=float(np.sort(v)[k - 1]))
    imgs = images(area, zone, first)
    from . import keskeytys, tilanteet

    kesk = keskeytys.assess(area_name, zone)
    for kk in kesk:
        imgs.update(kk.pop("kuvat"))
    tila = tilanteet.detect(area_name, sarja=sr, keskeytykset=kesk)
    to_wgs = Transformer.from_crs(area.crs, 4326, always_xy=True)
    zw = alerts._wgs(zone.simplify(20), area.crs)
    c = zone.representative_point()
    lon, lat = to_wgs.transform(c.x, c.y)
    pr = projects[0] if projects else area.meta.get("kohde", {})  # areas.yaml: kohde ilman rekisterin hanketta
    from . import yva

    first_d = str(first.date()) if first is not None else None
    yvat = [{"hanke": x.get("nimi"), **yva.of(x), "ajoitus": yva.timing(yva.of(x), first_d)}
            for x in projects if yva.of(x)]
    doc = {
        "alue": area_name, "nimi": pr.get("nimi") or area_name, "kunta": pr.get("kunta"),
        "vaihe": pr.get("vaihe_teksti"), "rekisteri_url": pr.get("rekisteri_url"), "rooli": area.role,
        "keskipiste": [round(lat, 5), round(lon, 5)], "keskipiste_km": [round(c.x / 1000, 1), round(c.y / 1000, 1)],
        "vyohyke": zw, "vyohyke_ha": round(zone.area / 1e4),
        "ensimmainen_muutos": first_d, "yva": yvat,
        "aikajana": tl, "sarja": sr, "kuvat": imgs, "tilanteet": tila, "keskeytykset": kesk, "laskettu": str(date.today()),
    }
    (area.out_dir / "kohde.json").write_text(json.dumps(doc, ensure_ascii=False))
    log.info("kirjoitettu %s (%d tapahtumaa, kuvat: %s)", area.out_dir / "kohde.json", len(tl), ", ".join(imgs))
    return doc

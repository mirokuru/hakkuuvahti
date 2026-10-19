"""Yhteiset apurit STAC-hakuun ja kuukausittaiseen välimuistiin."""
from __future__ import annotations

import json
import logging
import os
import shutil
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

log = logging.getLogger(__name__)
REFRESH_LAST = 2  # näin monta viimeisintä kuukautta haetaan uudelleen (change.py:n tarkistuspiste nojaa tähän)

# Ilman aikakatkaisua yksittäinen jumittunut HTTP-luku pysäyttää koko haun.
GDAL_NET = {"GDAL_HTTP_TIMEOUT": "60", "GDAL_HTTP_CONNECTTIMEOUT": "20", "GDAL_HTTP_MAX_RETRY": "5",
            "GDAL_HTTP_RETRY_DELAY": "3", "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
            "AWS_NO_SIGN_REQUEST": "YES"}
os.environ.update({k: v for k, v in GDAL_NET.items() if k not in os.environ})


def configure_rio() -> None:
    import odc.stac

    odc.stac.configure_rio(cloud_defaults=True, **GDAL_NET)


class StorageFull(RuntimeError):
    pass


def _free_gb(path: Path) -> float:
    """Vapaa tila. WSL:ssä virtuaalilevy kasvaa Windowsin levylle, joten /mnt/c on todellinen raja."""
    free = shutil.disk_usage(path).free
    if Path("/mnt/c").is_dir():
        free = min(free, shutil.disk_usage("/mnt/c").free)
    return free / 1e9


def _dir_gb(path: Path) -> float:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 1e9


def check_storage(cache_root: Path) -> None:
    from . import config

    st = config.params()["storage"]
    free, used = _free_gb(cache_root), _dir_gb(cache_root)
    if free < st["min_free_gb"]:
        raise StorageFull(f"vapaata tilaa {free:.0f} GB < {st['min_free_gb']} GB")
    if used > st["max_cache_gb"]:
        raise StorageFull(f"välimuisti {used:.1f} GB > {st['max_cache_gb']} GB")


def months(start: str, end: str) -> Iterator[pd.Period]:
    yield from pd.period_range(pd.Period(start, "M"), pd.Period(end, "M"), freq="M")


def _retry(fn, label: str, attempts: int = 4, wait_s: float = 30):
    """Uudelleenyritys ohimeneville virheille (HTTP 403/5xx, vanhentunut allekirjoitus, aikakatkaisu).
    Jokainen yritys hakee STAC-kohteet ja allekirjoitukset alusta."""
    for i in range(attempts):
        try:
            return fn()
        except StorageFull:
            raise
        except Exception as e:  # noqa: BLE001
            if i == attempts - 1:
                raise
            log.warning("%s: %s: %s, uusi yritys %d s päästä", label, type(e).__name__, str(e)[:120], wait_s * 2**i)
            time.sleep(wait_s * 2**i)


def _seen_path(nc: Path) -> Path:
    return nc.with_suffix(".seen.json")


def _write_nc(ds: xr.Dataset, nc: Path) -> None:
    tmp = nc.with_suffix(".tmp")
    enc = {v: {**ds[v].encoding, "zlib": True, "complevel": 4} for v in ds.data_vars}
    enc["time"] = {"units": "seconds since 1970-01-01", "dtype": "int64"}
    ds.to_netcdf(tmp, encoding=enc, engine="netcdf4")
    tmp.replace(nc)


def _merge(nc: Path, new: xr.Dataset | None, days: set) -> xr.Dataset | None:
    """Vanhan kuukausitiedoston päivät, joille tuli uusia STAC-kohteita, korvataan uudella haulla."""
    if not nc.exists():
        return new
    # decode_coords="all": spatial_ref (grid_mapping) koordinaatiksi kuten uudessa haussa (rio.write_crs);
    # muuten concat kaatuu: "{'spatial_ref'} is a coordinate in some datasets but not others" (Espoo 10/2026)
    with xr.open_dataset(nc, decode_coords="all") as f:
        old = f.load()
    keep = ~np.isin(pd.DatetimeIndex(old.time.values).date, list(days))
    old = old.isel(time=keep)
    for var in old.variables.values():  # tiedoston lukuun liittyvät koodausavaimet eivät kelpaa kirjoitukseen
        var.encoding = {k: var.encoding[k] for k in ("dtype", "scale_factor", "_FillValue") if k in var.encoding}
    if new is None or new.sizes.get("time", 0) == 0:
        return old if old.sizes["time"] else None
    out = xr.concat([old, new], dim="time", data_vars="minimal", coords="minimal", compat="override").sortby("time")
    for v in new.data_vars:
        out[v].encoding = new[v].encoding
    return out


def cached_monthly(
    cache_dir: Path,
    start: str,
    end: str,
    search: Callable[[pd.Period], list],
    load: Callable[[pd.Period, list], xr.Dataset | None],
    skip_months: set[int] = frozenset(),
    refresh_last: int = REFRESH_LAST,
) -> list[Path]:
    """Hakee kuukausi kerrallaan ja tallentaa NetCDF:ksi. Valmiit kuukaudet ohitetaan, paitsi
    viimeiset `refresh_last` kuukautta, koska niihin tulee vielä uusia kuvia.

    Inkrementaalisuus: haetut STAC-kohteet kirjataan tiedostoon <kk>.seen.json. Tuoreen kuukauden
    uudelleenhaussa ladataan vain päivät, joilla on uusia kohteita (esim. myöhemmin julkaistu
    toinen tiili samalta päivältä korvaa päivän kokonaan). Ilman seen-tiedostoa kuukausi haetaan kokonaan.
    Tyhjästä kuukaudesta jätetään .empty-merkki, ettei sitä haeta turhaan uudelleen."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    all_months = list(months(start, end))
    fresh = set(all_months[-refresh_last:]) if refresh_last else set()
    paths, failed = [], []
    for m in all_months:
        if m.month in skip_months:
            continue
        nc, empty, seen_f = cache_dir / f"{m}.nc", cache_dir / f"{m}.empty", _seen_path(cache_dir / f"{m}.nc")
        if m not in fresh and (nc.exists() or empty.exists()):
            if nc.exists():
                paths.append(nc)
            continue
        seen = set(json.loads(seen_f.read_text())) if seen_f.exists() and (nc.exists() or empty.exists()) else None
        check_storage(cache_dir.parents[1])

        def go(m=m, seen=seen):
            # Haku ja lataus samassa yrityksessä: uudelleenyritys hakee tuoreet allekirjoitukset
            items = search(m)
            ids = {i.id for i in items}
            if seen is None:
                return ids, None, load(m, items) if items else None
            days = {i.datetime.date() for i in items if i.id not in seen}
            if not days:
                return ids, set(), None
            log.info("haetaan %s %s: %d uutta päivää", cache_dir.name, m, len(days))
            return ids, days, load(m, [i for i in items if i.datetime.date() in days])

        if seen is None:
            log.info("haetaan %s %s", cache_dir.name, m)
        try:
            ids, days, ds = _retry(go, f"{cache_dir.name} {m}")
        except StorageFull:
            raise
        except Exception as e:  # noqa: BLE001
            # Ei .empty-merkkiä: kuukausi haetaan uudelleen seuraavalla ajolla
            log.error("%s %s ohitettiin: %s: %s", cache_dir.name, m, type(e).__name__, str(e)[:200])
            failed.append(str(m))
            if nc.exists():
                paths.append(nc)
            continue
        if days == set():  # ei uusia kohteita
            if nc.exists():
                paths.append(nc)
            continue
        if days is not None:
            ds = _merge(nc, ds, days)
        if ds is None or ds.sizes.get("time", 0) == 0:
            empty.touch()
            nc.unlink(missing_ok=True)
        else:
            empty.unlink(missing_ok=True)
            _write_nc(ds, nc)
            paths.append(nc)
        seen_f.write_text(json.dumps(sorted(ids)))
    if failed:
        log.error("%s: %d kuukautta epäonnistui (%s), aja haku uudelleen", cache_dir.name, len(failed), ", ".join(failed))
    return paths


def open_series(cache_dir: Path) -> xr.Dataset:
    files = sorted(cache_dir.glob("*.nc"))
    if not files:
        raise FileNotFoundError(f"ei välimuistia: {cache_dir}")
    return xr.open_mfdataset(files, combine="by_coords", data_vars="minimal", coords="minimal",
                             compat="override", join="outer")

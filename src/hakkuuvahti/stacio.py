"""Yhteiset apurit STAC-hakuun ja kuukausittaiseen välimuistiin."""
from __future__ import annotations

import logging
import os
import shutil
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pandas as pd
import xarray as xr

log = logging.getLogger(__name__)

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


def cached_monthly(
    cache_dir: Path,
    start: str,
    end: str,
    fetch_month: Callable[[pd.Period], xr.Dataset | None],
    skip_months: set[int] = frozenset(),
    refresh_last: int = 2,
) -> list[Path]:
    """Hakee kuukausi kerrallaan ja tallentaa NetCDF:ksi. Valmiit kuukaudet ohitetaan, paitsi
    viimeiset `refresh_last` kuukautta, koska niihin tulee vielä uusia kuvia.
    Tyhjästä kuukaudesta jätetään .empty-merkki, ettei sitä haeta turhaan uudelleen."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    all_months = list(months(start, end))
    fresh = set(all_months[-refresh_last:]) if refresh_last else set()
    paths, failed = [], []
    for m in all_months:
        if m.month in skip_months:
            continue
        nc, empty = cache_dir / f"{m}.nc", cache_dir / f"{m}.empty"
        if m not in fresh and (nc.exists() or empty.exists()):
            if nc.exists():
                paths.append(nc)
            continue
        check_storage(cache_dir.parents[1])
        log.info("haetaan %s %s", cache_dir.name, m)
        try:
            ds = _retry(lambda: fetch_month(m), f"{cache_dir.name} {m}")
        except StorageFull:
            raise
        except Exception as e:  # noqa: BLE001
            # Ei .empty-merkkiä: kuukausi haetaan uudelleen seuraavalla ajolla
            log.error("%s %s ohitettiin: %s: %s", cache_dir.name, m, type(e).__name__, str(e)[:200])
            failed.append(str(m))
            continue
        if ds is None or ds.sizes.get("time", 0) == 0:
            empty.touch()
            nc.unlink(missing_ok=True)
            continue
        empty.unlink(missing_ok=True)
        tmp = nc.with_suffix(".tmp")
        enc = {v: {**ds[v].encoding, "zlib": True, "complevel": 4} for v in ds.data_vars}
        enc["time"] = {"units": "seconds since 1970-01-01", "dtype": "int64"}
        ds.to_netcdf(tmp, encoding=enc, engine="netcdf4")
        tmp.replace(nc)
        paths.append(nc)
    if failed:
        log.error("%s: %d kuukautta epäonnistui (%s), aja haku uudelleen", cache_dir.name, len(failed), ", ".join(failed))
    return paths


def open_series(cache_dir: Path) -> xr.Dataset:
    files = sorted(cache_dir.glob("*.nc"))
    if not files:
        raise FileNotFoundError(f"ei välimuistia: {cache_dir}")
    return xr.open_mfdataset(files, combine="by_coords", data_vars="minimal", coords="minimal",
                             compat="override", join="outer")

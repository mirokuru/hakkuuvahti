"""Konfiguraation ja salaisuuksien lataus."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
CACHE_DIR = ROOT / "data" / "cache"
OUT_DIR = ROOT / "out"


def load_secrets() -> None:
    """Lataa avaimet ympäristöön. Järjestys: valmiit ympäristömuuttujat, $HAKKUUVAHTI_SECRETS,
    repon .env, ~/.config/hakkuuvahti/secrets.env, ~/.config/luontokartoittaja/secrets.env
    (sama MML-avain kuin käyttäjän toisessa projektissa). Avaimia ei koskaan tallenneta repoon.
    Tyhjä arvo ei peitä myöhemmän tiedoston arvoa."""
    candidates = [
        os.environ.get("HAKKUUVAHTI_SECRETS"),
        ROOT / ".env",
        Path.home() / ".config" / "hakkuuvahti" / "secrets.env",
        Path.home() / ".config" / "luontokartoittaja" / "secrets.env",
    ]
    from dotenv import dotenv_values

    for c in candidates:
        if c and Path(c).is_file():
            for k, v in dotenv_values(c).items():
                if v and not os.environ.get(k):
                    os.environ[k] = v


@cache
def _yaml(name: str) -> dict:
    with open(CONFIG_DIR / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def sources() -> dict:
    return _yaml("sources.yaml")


def kunnat() -> dict[str, str]:
    """Kunnan nimi -> kuntanumero (Tilastokeskus), Ryhdin lupien vertaamiseksi rekisterin kuntaan."""
    return _yaml("kunnat.yaml")


def params() -> dict:
    return _yaml("params.yaml")


@dataclass(frozen=True)
class Area:
    name: str
    bbox: tuple[float, float, float, float]
    crs: str
    role: str
    meta: dict

    @property
    def cache_dir(self) -> Path:
        p = CACHE_DIR / self.name
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def out_dir(self) -> Path:
        p = OUT_DIR / self.name
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def s1_resolution(self) -> float:
        return self.meta.get("s1_resolution", params()["s1"].get("resolution", 10))

    def bbox_wgs84(self) -> tuple[float, float, float, float]:
        from pyproj import Transformer

        t = Transformer.from_crs(self.crs, 4326, always_xy=True)
        return t.transform_bounds(*self.bbox)


def all_areas() -> dict[str, dict]:
    """Käsin määritellyt alueet (areas.yaml) ja hankelistasta generoidut (watchlist.yaml).
    Käsin määritelty voittaa samannimisen."""
    out = {}
    if (CONFIG_DIR / "watchlist.yaml").exists():
        out.update(_yaml("watchlist.yaml")["areas"])
    out.update(_yaml("areas.yaml")["areas"])
    return out


def area(name: str) -> Area:
    a = all_areas()[name]
    return Area(name=name, bbox=tuple(a["bbox"]), crs=_yaml("areas.yaml")["crs"], role=a.get("role", ""), meta=a)


def time_range() -> tuple[str, str]:
    t = params()["time"]
    start = str(t["start"])
    end = str(t["end"] or date.today())
    return start, end

"""Esiseula hankelistalle (PLAN §10): missä järjestyksessä alueiden satelliittiaikasarjat haetaan.

Halvat aineistot (ref.gpkg: metsämaski, metsänkäyttöilmoitukset, Ryhdin luvat) riittävät
arvioimaan, missä metsän raivaus on ylipäätään mahdollista ja missä paperisignaaleja jo on.
Vähämetsäiset alueet (kaupungit, teollisuusalueet) siirretään jonon loppuun, ei pois:
niissäkin voi olla metsäsaarekkeita."""
from __future__ import annotations

import logging

import pandas as pd
from shapely.geometry import box

from . import alerts, config

log = logging.getLogger(__name__)
# Vaiheet, joissa YVA tai kaava on kesken: raivaus ennen menettelyn loppua on tässä vaiheessa uutinen
EARLY = {"esiselvitys", "kaavoitus", "yva_vireilla"}


def area_row(name: str, p: dict) -> dict:
    import geopandas as gpd

    area = config.area(name)
    bb = box(*area.bbox)
    row = {"alue": name, "vaiheet": ",".join(area.meta.get("vaiheet", [])),
           "km2": round(bb.area / 1e6, 1), "sijainti_arvio": bool(area.meta.get("sijainti_arvio"))}
    ref = area.cache_dir / "ref.gpkg"
    if not ref.exists():
        return {**row, "metsa_osuus": None}
    try:
        forest = gpd.read_file(ref, layer="metsamaski", bbox=area.bbox)
        row["metsa_osuus"] = round(forest.union_all().intersection(bb).area / bb.area, 2) if len(forest) else 0.0
    except Exception:  # noqa: BLE001 - taso puuttuu
        row["metsa_osuus"] = None
    try:
        d = alerts.declarations(area)
        since = pd.Timestamp(str(p["l1_from"]), tz="UTC")
        luc = d[(d.saapui >= since) & d.apply(lambda r: alerts._is_luc(r, p), axis=1)] if len(d) else d
        row["luc_ha"] = round(luc.union_all().area / 1e4, 1) if len(luc) else 0.0
    except Exception:  # noqa: BLE001
        row["luc_ha"] = None
    perm = alerts.permits(area)
    hits = alerts._permit_hits(perm, bb, p)
    row["luvat_m2"] = round(float(hits.ala.sum())) if len(hits) else 0
    return row


def score(r: dict, min_forest: float) -> tuple:
    """Pienempi = aiemmin. 1) paperisignaali jo olemassa, 2) metsää riittävästi, 3) vaihe kesken, 4) metsän osuus."""
    early = bool(EARLY & set(filter(None, r["vaiheet"].split(","))))
    forest = r["metsa_osuus"] if r["metsa_osuus"] is not None else 0.5
    signal = (r.get("luc_ha") or 0) >= config.params()["alerts"]["l1_luc_min_ha"] or (r.get("luvat_m2") or 0) >= \
        config.params()["alerts"]["l1b_min_m2"]
    low = forest < min_forest
    # Kaupungeissa on paljon tavallisia lupia: signaali nostaa kärkeen vain metsäisellä alueella
    return (not (signal and not low), low, not early, -forest)


def run(min_forest: float = 0.3) -> pd.DataFrame:
    p = config.params()["alerts"]
    from .projects import WATCHLIST

    import yaml

    names = list(yaml.safe_load(WATCHLIST.read_text())["areas"])
    rows = [area_row(n, p) for n in names]
    df = pd.DataFrame(rows)
    df["jarjestys"] = [score(r, min_forest) for r in rows]
    df = df.sort_values("jarjestys").drop(columns="jarjestys").reset_index(drop=True)
    df["vahametsainen"] = df.metsa_osuus.fillna(1) < min_forest
    out = config.ROOT / "out" / "watchlist" / "jarjestys.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    log.info("kirjoitettu %s (%d aluetta, vähämetsäisiä %d)", out, len(df), int(df.vahametsainen.sum()))
    return df

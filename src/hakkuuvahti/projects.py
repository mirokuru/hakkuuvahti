"""Hankelista: Datakeskushankkeiden kansallinen rekisteri -> seurattavat alueet (watchlist).

Lähde: Datakeskushankkeiden kansallinen rekisteri (www.datakeskusrekisteri.fi), CC BY 4.0.
Rekisteri on esiversio, ja osa sijainneista on arvioita. Tarkkuus kirjataan jokaiselle alueelle.

Tulosteet:
  data/hankkeet/hankkeet.gpkg   tasot `hankkeet` (pisteet), `alueet` (tarkastelualueet)
  config/watchlist.yaml         generoitu, config.area() lukee sen areas.yaml:n lisäksi"""
from __future__ import annotations

import json
import logging
import math
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
import yaml
from shapely.geometry import box, shape

from . import config, yva

log = logging.getLogger(__name__)
URL = "https://www.datakeskusrekisteri.fi/data/hankkeet.json"
UA = "hakkuuvahti/0.1 (metsänraivausten seuranta; ei kaupallinen)"
DIR = config.ROOT / "data" / "hankkeet"
WATCHLIST = config.CONFIG_DIR / "watchlist.yaml"

# Vaiheet, joissa raivaus voi vielä olla edessä tai käynnissä
WATCH_PHASES = {"esiselvitys", "kaavoitus", "yva_vireilla", "yva_paattynyt", "lupamenettely", "rakenteilla"}
SNAP = 100  # m; alueet kohdistetaan 100 m:n hilaan, jolloin S2 (10 m) ja S1 (20 m) hilat osuvat kohdalleen


def download(force: bool = False) -> Path:
    DIR.mkdir(parents=True, exist_ok=True)
    out = DIR / f"datakeskusrekisteri_{date.today()}.json"
    if out.exists() and not force:
        return out
    r = requests.get(URL, headers={"User-Agent": UA}, timeout=120)
    r.raise_for_status()
    out.write_bytes(r.content)
    log.info("ladattu %s (%d kt)", out.name, len(r.content) // 1024)
    return out


def load(path: Path) -> gpd.GeoDataFrame:
    d = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for x in d["hankkeet"]:
        h = x["hanke"]
        toimija = (h.get("toimija") or {}).get("nimi") if isinstance(h.get("toimija"), dict) else None
        rows.append({
            "id": h["id"], "nimi": h["nimi"], "kunta": h["kunta"], "maakunta": h["maakunta"],
            "vaihe": h["vaihe"], "toimija": toimija, "teho_mw": h["teho_mw"],
            "pinta_ala_ha": h["pinta_ala_ha"], "kaava_ala_ha": h["kaava_ala_ha"],
            "sijainti_tyyppi": h["sijainti_alue_tyyppi"], "yva_diaarinumero": h["yva_diaarinumero"],
            "kaavatunnus": h["kaavatunnus"], "paivitetty": h["paivitetty_pvm"],
            "rekisteri_url": f"https://www.datakeskusrekisteri.fi/hankkeet/{h['id']}",
            "alue_geom": json.dumps(h["sijainti_alue"]) if h["sijainti_alue"] else None,
            "lat": h["sijainti_lat"], "lon": h["sijainti_lon"],
            "yva": json.dumps(yva.from_record(x), ensure_ascii=False),
        })
    df = pd.DataFrame(rows)
    g = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lon, df.lat), crs=4326)
    g.attrs["paivitetty"] = d["paivitetty_pvm"]
    return g


def _num(v) -> float:
    return float(v) if v is not None and v == v else 0.0


def aoi_side_m(row) -> float:
    """Tarkastelualueen sivu. Tarkka sijainti: hankealue + 1 km reunat, vähintään 3 km.
    Arvio: 5 km, koska sijainti voi olla pielessä."""
    if row.sijainti_tyyppi in ("tontti", "kaava_alue"):
        ha = max(_num(row.pinta_ala_ha), _num(row.kaava_ala_ha))
        return min(max(3000.0, 2 * math.sqrt(ha * 1e4) + 2000), 8000.0)
    return 5000.0


def build_aois(g: gpd.GeoDataFrame, crs: str) -> gpd.GeoDataFrame:
    w = g[g.vaihe.isin(WATCH_PHASES) & g.lat.notna()].to_crs(crs).copy()
    boxes = []
    for _, r in w.iterrows():
        if isinstance(r.alue_geom, str):
            poly = gpd.GeoSeries([shape(json.loads(r.alue_geom))], crs=4326).to_crs(crs).iloc[0]
            b = poly.buffer(1000).envelope
        else:
            s = aoi_side_m(r) / 2
            b = box(r.geometry.x - s, r.geometry.y - s, r.geometry.x + s, r.geometry.y + s)
        boxes.append(b)
    # Yhdistetään päällekkäiset laatikot (toistetaan, kunnes mikään ei enää leikkaa),
    # ettei samaa dataa ladata kahdesti
    groups = [([k], b) for k, b in enumerate(boxes)]
    changed = True
    while changed:
        changed = False
        for a_i in range(len(groups)):
            for b_i in range(a_i + 1, len(groups)):
                if groups[a_i][1].intersects(groups[b_i][1]):
                    ma, ga = groups[a_i]
                    mb, gb = groups.pop(b_i)
                    groups[a_i] = (ma + mb, box(*ga.union(gb).bounds))
                    changed = True
                    break
            if changed:
                break

    out = []
    for idx, geom in groups:
        members = w.iloc[idx]
        xmin, ymin, xmax, ymax = geom.bounds
        bb = [math.floor(xmin / SNAP) * SNAP, math.floor(ymin / SNAP) * SNAP,
              math.ceil(xmax / SNAP) * SNAP, math.ceil(ymax / SNAP) * SNAP]
        out.append({
            "name": _slug(members.kunta.mode().iloc[0]),
            "bbox": bb, "km2": (bb[2] - bb[0]) * (bb[3] - bb[1]) / 1e6,
            "hankkeet": members.nimi.tolist(), "ids": members.id.tolist(),
            "vaiheet": sorted(set(members.vaihe)), "sijainti_arvio": bool((members.sijainti_tyyppi == "arvio").any()),
            "geometry": box(*bb),
        })
    res = gpd.GeoDataFrame(out, crs=crs)
    # Yksikäsitteiset nimet
    res["name"] = _dedupe(res["name"].tolist())
    return res


def _slug(kunta: str) -> str:
    import re
    import unicodedata

    s = unicodedata.normalize("NFKD", kunta).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "alue"


def _dedupe(names: list[str]) -> list[str]:
    seen, out = {}, []
    for n in names:
        seen[n] = seen.get(n, 0) + 1
        out.append(n if seen[n] == 1 else f"{n}_{seen[n]}")
    if len(set(out)) != len(out):
        return [f"{n}_{i}" for i, n in enumerate(out)]
    return out


def storage_estimate_gb(km2: float) -> float:
    """Mitattu Muhoksesta (100 km², 2023-01 ->): S2 ~0.40 GB/kk/1000 km², S1 10 m ~0.29 GB/kk/1000 km².
    S1 20 m:n hilassa on neljäsosa tästä."""
    p = config.params()
    start, end = config.time_range()
    months = len(pd.period_range(start, end, freq="M"))
    s2_months = months * (12 - len(p["seasons"]["dark"])) / 12
    s1_factor = (10 / p["s1"].get("resolution", 10)) ** 2
    return km2 / 1000 * (0.40 * s2_months + 0.29 * s1_factor * months)


def run(force: bool = False) -> gpd.GeoDataFrame:
    path = download(force)
    g = load(path)
    crs = yaml.safe_load((config.CONFIG_DIR / "areas.yaml").read_text())["crs"]
    aois = build_aois(g, crs)
    gpkg = DIR / "hankkeet.gpkg"
    g.drop(columns=["alue_geom"]).to_file(gpkg, layer="hankkeet", driver="GPKG")
    a = aois.copy()
    for c in ("hankkeet", "ids", "vaiheet", "bbox"):
        a[c] = a[c].map(json.dumps, na_action="ignore") if c != "hankkeet" else a[c].map(lambda v: "; ".join(v))
    a.to_file(gpkg, layer="alueet", driver="GPKG")

    wl = {
        "generated": str(date.today()),
        "source": "Datakeskushankkeiden kansallinen rekisteri (www.datakeskusrekisteri.fi), CC BY 4.0",
        "register_updated": g.attrs.get("paivitetty"),
        "areas": {
            r["name"]: {
                "role": "watch", "bbox": r["bbox"], "hankkeet": r["hankkeet"], "rekisteri_ids": r["ids"],
                "vaiheet": r["vaiheet"], "sijainti_arvio": r["sijainti_arvio"],
            } for _, r in aois.iterrows()
        },
    }
    WATCHLIST.write_text("# GENEROITU: hakkuuvahti projects. Älä muokkaa käsin.\n"
                         + yaml.safe_dump(wl, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")

    n_watch = int(g.vaihe.isin(WATCH_PHASES).sum())
    no_loc = g[g.vaihe.isin(WATCH_PHASES) & g.lat.isna()]
    km2 = aois.km2.sum()
    log.info("rekisterissä %d hanketta, seurattavassa vaiheessa %d, joista ilman sijaintia %d",
             len(g), n_watch, len(no_loc))
    log.info("%d tarkastelualuetta, yhteensä %.0f km², arvio välimuistista %.0f GB",
             len(aois), km2, storage_estimate_gb(km2))
    return aois

"""Hälytykset käyttäjille (PLAN §13): kaikkien alueiden halytykset.json yhdeksi listaksi
hälytyslistasivun tietokantaan (dokumentti per hälytys).

Kontrollialueet (role: negative) jätetään pois. Geometria yksinkertaistetaan sivua varten."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone

from shapely.geometry import mapping, shape

from . import config

log = logging.getLogger(__name__)
DROP = {"tila", "huomio"}  # tila pidetään sivun omassa tietokannassa (käyttäjät merkitsevät)


def doc_id(alert_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", alert_id)


def run() -> list[dict]:
    from pyproj import Transformer

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    to_tm = Transformer.from_crs(4326, 3067, always_xy=True)
    docs = []
    for name in config.all_areas():
        area = config.area(name)
        f = area.out_dir / "halytykset.json"
        if area.role == "negative" or not f.exists():
            continue
        for a in json.loads(f.read_text()):
            g = shape(a["geometria"])
            c = g.representative_point()
            d = {k: v for k, v in a.items() if k not in DROP}
            d["geometria"] = mapping(g.simplify(1e-4, preserve_topology=True))
            d["keskipiste"] = [round(c.y, 5), round(c.x, 5)]
            x, y = to_tm.transform(c.x, c.y)
            d["keskipiste_km"] = [round(x / 1000, 1), round(y / 1000, 1)]  # ETRS-TM35FIN, yleiskartta
            d["viety"] = now
            docs.append({"id": doc_id(a["id"]), "data": d})
    _kohteet(now)
    _kattavuus(now)
    out = config.ROOT / "out" / "halytykset_export.json"
    out.write_text(json.dumps(docs, ensure_ascii=False))
    # Yksi tiedosto per dokumentti tietokantaan kirjoittamista varten (ArtifactData file_path)
    per = out.with_suffix("")
    per.mkdir(exist_ok=True)
    for f in per.glob("*.json"):
        f.unlink()
    for d in docs:
        (per / f"{d['id']}.json").write_text(json.dumps(d["data"], ensure_ascii=False))
    log.info("kirjoitettu %s: %d hälytystä, %.0f kt", out, len(docs), out.stat().st_size / 1024)
    return docs


def _kohteet(now: str) -> None:
    """Kohdenäkymät: kohde.json -> kokoelma kohteet, kuvat data-URI:na -> kokoelma kuvat (yksi per kuva,
    jotta dokumentti pysyy alle 256 KiB ja sivu lataa kuvat vasta kohdenäkymässä)."""
    import base64

    kd, kv = config.ROOT / "out" / "kohteet_export", config.ROOT / "out" / "kuvat_export"
    for d in (kd, kv):
        d.mkdir(exist_ok=True)
        for f in d.glob("*.json"):
            f.unlink()
    n = 0
    for name in config.all_areas():
        area = config.area(name)
        f = area.out_dir / "kohde.json"
        if area.role == "negative" or not f.exists():
            continue
        doc = json.loads(f.read_text())
        kuvat = {}
        for k, v in doc.pop("kuvat", {}).items():
            img = area.out_dir / v["tiedosto"]
            if not img.exists():
                continue
            b64 = base64.b64encode(img.read_bytes()).decode()
            kid = doc_id(f"{name}__{k}")
            (kv / f"{kid}.json").write_text(json.dumps({"alue": name, "laji": k, "kuvaus": v["kuvaus"],
                                                        "data": "data:image/jpeg;base64," + b64}))
            kuvat[k] = {"id": kid, "kuvaus": v["kuvaus"]}
        doc["kuvat"] = kuvat
        doc["viety"] = now
        (kd / f"{doc_id(name)}.json").write_text(json.dumps(doc, ensure_ascii=False))
        n += 1
    log.info("kohteita %d", n)


def _kattavuus(now: str) -> None:
    """Mitkä seurattavat alueet on jo analysoitu (kohde.json) ja mitkä odottavat: sivu näyttää kattavuuden,
    jottei hälytysten puuttumista luettaisi rauhalliseksi tilanteeksi alueella, jota ei ole vielä käyty läpi."""
    tehty, odottaa = [], []
    for name, meta in config.all_areas().items():
        if meta.get("role") == "negative":
            continue
        f = config.ROOT / "out" / name / "kohde.json"
        nimi = (meta.get("hankkeet") or [None])[0] or meta.get("name") or name
        if f.exists():
            k = json.loads(f.read_text())
            tehty.append({"alue": name, "nimi": k.get("nimi") or nimi, "laskettu": k.get("laskettu")})
        else:
            odottaa.append({"alue": name, "nimi": nimi})
    doc = {"alueita": len(tehty) + len(odottaa), "analysoitu": sorted(tehty, key=lambda x: x["nimi"]),
           "odottaa": sorted(odottaa, key=lambda x: x["nimi"]), "viety": now}
    d = config.ROOT / "out" / "meta_export"
    d.mkdir(exist_ok=True)
    (d / "kattavuus.json").write_text(json.dumps(doc, ensure_ascii=False))
    log.info("kattavuus: %d / %d aluetta analysoitu", len(tehty), doc["alueita"])

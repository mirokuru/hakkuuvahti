"""Viikoittainen päivitys (docs/migraatio.md, vaihe 2): kaikille haetuille alueille uusimmat kuukaudet
(viranomaisaineistot, S2, S1), sitten change -> alerts -> kohde, lopuksi export.

Haku on inkrementaalinen (stacio.cached_monthly: vain uudet STAC-kohteet), samoin muutosanalyysi
(change.run: tallennettu pohjataso ja vahvistuksen tila, data/tila/). Analyysi ajetaan samassa lukossa kuin hankelistan ensihaku (out/watchlist/analysis.lock),
ettei muisti lopu. Yhteenveto (uudet hälytykset, virheet) -> out/paivitys/<aikaleima>.json."""
from __future__ import annotations

import fcntl
import json
import logging
import time
from contextlib import contextmanager
from datetime import datetime

from . import config

log = logging.getLogger(__name__)
WATCH = config.OUT_DIR / "watchlist"


class _ErrorCounter(logging.Handler):
    """Haku kirjaa epäonnistuneet kuukaudet virheinä mutta ei nosta poikkeusta; lasketaan ne."""

    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage()[:200])


@contextmanager
def _analysis_lock():
    WATCH.mkdir(parents=True, exist_ok=True)
    with open(WATCH / "analysis.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def areas() -> list[str]:
    """Alueet, joiden ensihaku on valmis. Hankelistan alueilta vaaditaan run2.sh:n .fetched-merkki,
    ettei päivitys hae samaa aluetta yhtä aikaa ensihaun kanssa. Kontrollialueet jätetään pois."""
    manual = set(config._yaml("areas.yaml")["areas"])
    out = []
    for name, a in config.all_areas().items():
        if a.get("role") == "negative" or not any((config.CACHE_DIR / name / "s2").glob("*.nc")):
            continue
        if name not in manual and not (WATCH / f"{name}.fetched").exists():
            continue
        out.append(name)
    return out


def _ids(area: config.Area) -> set[str]:
    f = area.out_dir / "halytykset.json"
    return {a["id"] for a in json.loads(f.read_text())} if f.exists() else set()


def _one(name: str, fetch: bool) -> dict:
    from . import alerts, change, fetch_ref, fetch_s1, fetch_s2, kohde

    area = config.area(name)
    before = _ids(area)
    errors = _ErrorCounter()
    root = logging.getLogger("hakkuuvahti")
    root.addHandler(errors)
    t0 = time.monotonic()
    res: dict = {"alue": name}
    try:
        if fetch:
            fetch_ref.run(name)
            fetch_s2.run(name)
            fetch_s1.run(name)
        with _analysis_lock():
            change.run(name)
            alerts.run(name)
            kohde.run(name)
    except Exception as e:  # noqa: BLE001 - yksi alue ei kaada koko ajoa
        log.exception("%s epäonnistui", name)
        res["virhe"] = f"{type(e).__name__}: {str(e)[:200]}"
    finally:
        root.removeHandler(errors)
    after = _ids(area)
    res.update(uudet=sorted(after - before), poistuneet=sorted(before - after), halytyksia=len(after),
               lokivirheet=errors.messages, kesto_min=round((time.monotonic() - t0) / 60, 1))
    return res


def publish() -> bool:
    """out/sivu -> Vercel Blob ja sivun päivitys (site/scripts/julkaise.mjs)."""
    import subprocess

    script = config.ROOT / "site" / "scripts" / "julkaise.mjs"
    r = subprocess.run(["node", str(script)], capture_output=True, text=True)
    for line in (r.stdout + r.stderr).strip().splitlines()[-6:]:
        log.info("julkaisu: %s", line)
    return r.returncode == 0


def run(names: list[str] | None = None, fetch: bool = True, julkaise: bool = False) -> dict:
    from . import export

    names = names or areas()
    started = datetime.now().isoformat(timespec="seconds")
    log.info("päivitys: %d aluetta", len(names))
    results = []
    for i, n in enumerate(names, 1):
        log.info("== %s (%d/%d)", n, i, len(names))
        results.append(_one(n, fetch))
    export.run()
    summary = {
        "alku": started, "loppu": datetime.now().isoformat(timespec="seconds"), "haku": fetch,
        "alueet": results,
        "uudet_yhteensa": sum(len(r["uudet"]) for r in results),
        "epaonnistuneet": [r["alue"] for r in results if "virhe" in r],
        "lokivirheita": [r["alue"] for r in results if r["lokivirheet"]],
    }
    if julkaise:
        summary["julkaistu"] = publish()
    d = config.OUT_DIR / "paivitys"
    d.mkdir(exist_ok=True)
    (d / f"{started.replace(':', '')}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    log.info("päivitys valmis: %d uutta hälytystä, epäonnistui: %s", summary["uudet_yhteensa"],
             ", ".join(summary["epaonnistuneet"]) or "ei mitään")
    return summary

"""Rajapintojen terveystarkistus: vastaako jokainen config/sources.yaml-osoite, löytyvätkö
tasot ja odotetut kentät, toimivatko avaimet. Ajetaan ennen analyysia ja aina, kun
Metsäkeskus tai SYKE muuttaa rajapintojaan."""
from __future__ import annotations

import os
import re

import requests

from . import config

TIMEOUT = 60


def _get(url: str, **params) -> requests.Response:
    r = requests.get(url, params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r


def _wfs_fields(url: str, layer: str, extra: dict) -> set[str]:
    r = _get(url, service="WFS", version="2.0.0", request="DescribeFeatureType", typeNames=layer, **extra)
    return set(re.findall(r'name="([^"]+)"', r.text))


def _check_wfs(name: str, url: str, layer: str, fields: list[str], extra: dict) -> tuple[bool, str]:
    found = _wfs_fields(url, layer, extra)
    missing = [f for f in fields if f not in found]
    if not found:
        return False, f"{layer}: tasoa ei löytynyt"
    if missing:
        return False, f"{layer}: puuttuvat kentät {missing}"
    return True, f"{layer}: {len(found)} kenttää ok"


def run() -> bool:
    config.load_secrets()
    src = config.sources()
    results: list[tuple[str, bool, str]] = []

    def check(name, fn):
        try:
            ok, msg = fn()
        except Exception as e:  # noqa: BLE001 - raportoidaan kaikki virheet
            ok, msg = False, f"{type(e).__name__}: {e}"
        results.append((name, ok, msg))

    # Havaintodata
    for key in ("sentinel2", "sentinel1"):
        s = src["observation"][key]

        def stac(s=s):
            r = _get(f"{s['stac']}/collections/{s['collection']}")
            return True, f"{s['collection']}: {r.json().get('title', 'ok')}"

        check(key, stac)

    # Metsäkeskus
    mk = src["reference"]["metsakeskus"]
    for key in ("forestusedeclaration", "forestmask", "stand"):
        s = mk[key]
        check(f"metsakeskus.{key}", lambda s=s: _check_wfs(key, s["url"], s["layer"], s["fields"], {}))

    def chm():
        r = _get(mk["chm_newest"]["url"], service="WMS", request="GetCapabilities")
        ok = f"<Name>{mk['chm_newest']['layer']}</Name>" in r.text
        return ok, "WMS-taso löytyi" if ok else "WMS-tasoa ei löytynyt"

    check("metsakeskus.chm_newest", chm)

    # SYKE
    syke = src["reference"]["syke"]
    uid = os.environ.get(syke["userid_env"])
    extra = {"sykeuserid": uid} if uid else {}
    for group in ("protected_sites", "groundwater"):
        s = syke[group]
        for lname, ly in s["layers"].items():
            check(f"syke.{lname}", lambda s=s, ly=ly: _check_wfs(lname, s["url"], ly["layer"], ly["fields"], extra))
    results.append(("syke.userid", bool(uid), "asetettu" if uid else
                    f"{syke['userid_env']} puuttuu (suositus, ei pakollinen: gistuki@syke.fi)"))

    # Ryhti
    ry = src["reference"]["ryhti"]
    for cname, path in ry["collections"].items():
        def ryhti(path=path):
            r = _get(f"{ry['base']}/{path}", f="application/json")
            return True, r.json().get("title", "ok")

        check(f"ryhti.{cname}", ryhti)

    # MML
    mml = src["reference"]["mml"]
    key = os.environ.get(mml["key_env"])

    def mml_check():
        if not key:
            return False, f"{mml['key_env']} puuttuu"
        r = requests.get(mml["wmts"], params={"service": "WMTS", "request": "GetCapabilities", "api-key": key},
                         timeout=TIMEOUT)
        if r.status_code != 200:
            return False, f"HTTP {r.status_code}"
        ok = f"<ows:Identifier>{mml['ortokuva_layer']}</ows:Identifier>" in r.text
        return ok, "avain toimii, ortokuva löytyi" if ok else "avain toimii, mutta ortokuvatasoa ei löytynyt"

    check("mml", mml_check)

    width = max(len(n) for n, _, _ in results)
    for name, ok, msg in results:
        print(f"{'OK ' if ok else 'XX '} {name:<{width}}  {msg}")
    return all(ok for n, ok, _ in results if n != "syke.userid")

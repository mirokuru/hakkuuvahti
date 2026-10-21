import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, box, mapping

from hakkuuvahti import alerts, config, lajit

P = config.params()["lajit"]


class _Area:
    name = "testi"
    crs = "EPSG:3067"


def _obs(rows):
    df = pd.DataFrame(rows)
    return gpd.GeoDataFrame(df.drop(columns=["x", "y"]), geometry=gpd.points_from_xy(df.x, df.y), crs=3067)


def _o(laji, x, y, liite_iv=False, uhanalaisuus="LC"):
    return {"tunniste": f"{laji}{x}", "taksoni": f"MX.{laji}", "laji": laji, "tieteellinen": laji, "pvm": "2025-05-12",
            "tarkkuus_m": 10, "uhanalaisuus": uhanalaisuus, "liite_iv": liite_iv, "erityisesti_suojeltava": False,
            "sensitiivinen": False, "aineisto": None, "lisenssi": None, "x": x, "y": y}


def _alert(tyyppi, geom):
    g = gpd.GeoSeries([geom], crs=3067).to_crs(4326).iloc[0]
    return {"tyyppi": tyyppi, "geometria": mapping(g), "kuvaus": "", "korotukset": [], "todisteet": []}


def test_annotate_nearby_annex_iv_escalates_and_far_or_permit_ignored(monkeypatch):
    sq = box(400000, 7000000, 401000, 7001000)
    obs = _obs([_o("viitasammakko", 401030, 7000500, liite_iv=True),   # 30 m päässä -> mukaan
                _o("saukko", 401200, 7000500, liite_iv=True),          # 200 m -> ei
                _o("hömötiainen", 400500, 7000500, uhanalaisuus="EN")])  # alueella, ei korotusta yksin
    monkeypatch.setattr(lajit, "observations", lambda area: obs)
    monkeypatch.setattr(alerts, "declarations_raw", lambda area: gpd.GeoDataFrame(geometry=[], crs=3067))
    a, permit = _alert("paperisignaali", sq), _alert("lupasignaali", sq)
    lajit.annotate(_Area, [a, permit], P)
    names = [s["laji"] for s in a["luontoarvot"]["lajit"]]
    assert names == ["viitasammakko", "hömötiainen"]
    assert a["korotukset"] == ["luontoarvo"]
    assert "LsL 78 §" in a["luontoarvot"]["teksti"] and "12.5.2025" in a["luontoarvot"]["teksti"]
    assert a["kuvaus"] == ""
    assert "luontoarvot" not in permit


def test_annotate_threatened_only_no_escalation(monkeypatch):
    sq = box(400000, 7000000, 401000, 7001000)
    monkeypatch.setattr(lajit, "observations", lambda area: _obs([_o("hömötiainen", 400500, 7000500, uhanalaisuus="EN")]))
    monkeypatch.setattr(alerts, "declarations_raw", lambda area: gpd.GeoDataFrame(geometry=[], crs=3067))
    a = _alert("ensimmaiset_merkit", sq)
    lajit.annotate(_Area, [a], P)
    assert a["korotukset"] == [] and "uhanalaisuus EN" in a["luontoarvot"]["teksti"] and "LsL 78" not in a["luontoarvot"]["teksti"]

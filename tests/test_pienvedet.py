import geopandas as gpd
from shapely.geometry import LineString, Point, box

from hakkuuvahti import alerts, config, lajit, pienvedet

from test_lajit import _alert, _Area

P = config.params()["lajit"]


def _layers(lahteet=(), purot=(), virtavedet=()):
    return {
        pienvedet.LAHTEET: gpd.GeoDataFrame({"mtk_id": list(range(len(lahteet)))},
                                            geometry=[Point(*p) for p in lahteet], crs=3067),
        pienvedet.PUROT: gpd.GeoDataFrame(
            {"tunniste": [i for i, _ in enumerate(purot)], "ennluontil": [k for k, _ in purot],
             "valumaala": [2.0] * len(purot), "uomapituus": [100.0] * len(purot), "tarkkuus": ["tarkka"] * len(purot)},
            geometry=[LineString(c) for _, c in purot], crs=3067),
        pienvedet.VIRTAVEDET: gpd.GeoDataFrame(geometry=[LineString(c) for c in virtavedet], crs=3067),
    }


def test_near_lists_springs_and_streams_within_distance():
    sq = box(400000, 7000000, 401000, 7001000)
    L = _layers(lahteet=[(400500, 7000500), (401200, 7000500)],          # alueella / 200 m päässä
                purot=[(5, [(401030, 7000000), (401030, 7001000)])],     # 30 m päässä
                virtavedet=[[(400100, 7000000), (400100, 7001000)]])
    got = pienvedet.near(L, sq, 50)
    assert [o["tyyppi"] for o in got] == ["lähde", "puro"]  # virtavesi ohitetaan, kun Purohelmen uoma on lähellä
    assert got[0]["etaisyys_m"] == 0 and got[1]["etaisyys_m"] == 30
    assert got[1]["luonnontila"] == "täysin luonnontilainen"
    assert pienvedet.notable(got)
    t = pienvedet.text(got, 50)
    assert "lähde (maastotietokanta; alueella tai reunalla)" in t and "vesilaki 2 luku 11 §" in t
    assert "puro (Purohelmi-mallin ennustettu luonnontila: täysin luonnontilainen 1; lähin 30 m päässä)" in t
    epa = dict(got[1], tarkkuus="epätarkka")
    assert not pienvedet.notable([epa])  # epätarkka ennuste ei korota


def test_near_ditch_like_stream_is_not_notable():
    sq = box(400000, 7000000, 401000, 7001000)
    got = pienvedet.near(_layers(purot=[(1, [(400500, 7000000), (400500, 7001000)])],
                                 virtavedet=[[(400100, 7000000), (400100, 7001000)]]), sq, 50)
    assert [o["tyyppi"] for o in got] == ["puro"] and not pienvedet.notable(got)
    got = pienvedet.near(_layers(virtavedet=[[(400100, 7000000), (400100, 7001000)]]), sq, 50)
    assert got == [{"tyyppi": "virtavesi", "tunniste": "mtk:36312", "lahde": "MML, maastotietokanta",
                    "etaisyys_m": 0, "kpl": 1}]


def test_annotate_adds_small_waters(monkeypatch):
    sq = box(400000, 7000000, 401000, 7001000)
    monkeypatch.setattr(lajit, "observations", lambda area: None)
    monkeypatch.setattr(alerts, "declarations_raw", lambda area: gpd.GeoDataFrame(geometry=[], crs=3067))
    monkeypatch.setattr(pienvedet, "layers", lambda area: _layers(lahteet=[(400500, 7000500)]))
    a = _alert("paperisignaali", sq)
    lajit.annotate(_Area, [a], P)
    assert a["luontoarvot"]["pienvedet"][0]["tyyppi"] == "lähde" and "pienvesi" in a["korotukset"]
    assert "pienvesiä" in a["luontoarvot"]["teksti"]

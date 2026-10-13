import numpy as np

from hakkuuvahti import config, keskeytys

K = config.params()["keskeytys"]


def _masks():
    zone = np.zeros((200, 200), bool)
    zone[:100] = True
    return zone, ~zone


def test_clearing_in_zone_is_significant():
    zone, ctrl = _masks()
    drop = np.zeros_like(zone)
    drop[10:40, 10:40] = True  # 900 px = 9 ha
    r = keskeytys.compare(drop, zone, ctrl, 0.01, 0.5)
    assert r["vyohyke_ha"] == 9.0 and r["kontrolli_ha"] == 0.0
    assert keskeytys.significant(r, K)


def test_haze_everywhere_is_not_significant():
    """Utu tai vuodenaika: laskua yhtä paljon vyöhykkeellä ja kontrollimetsässä."""
    zone, ctrl = _masks()
    drop = np.zeros_like(zone)
    drop[10:40, 10:40] = True
    drop[110:140, 10:40] = True
    r = keskeytys.compare(drop, zone, ctrl, 0.01, 0.5)
    assert r["kontrolli_ha"] == 9.0
    assert not keskeytys.significant(r, K)


def test_small_patches_are_ignored():
    zone, ctrl = _masks()
    drop = np.zeros_like(zone)
    drop[10:14, 10:14] = True  # 0,16 ha
    r = keskeytys.compare(drop, zone, ctrl, 0.01, 0.5)
    assert r["vyohyke_ha"] == 0.0


def test_situation_from_change_after_order(monkeypatch):
    from test_tilanteet import _decl, _row, _setup  # noqa: F401
    from shapely.geometry import box

    from hakkuuvahti import tilanteet

    _setup(monkeypatch, "kaavoitus", _decl([_row("a", 10, box(0, 0, 100, 100))]), [])
    o = {"pvm": "2026-10-06", "maaraaika": "2026-10-23", "viranomainen": "Lupa- ja valvontavirasto",
         "laji": "keskeytyskehotus", "tila": "muutosta", "laskettu": "2026-10-13",
         "s2": {"vertailukuva": "2026-10-01", "kuvat": [{"pvm": "2026-10-11", "vyohyke_ha": 12.0, "kontrolli_ha": 0.5,
                                                          "muutosta": True, "luotettava": True}]},
         "s1": {"muutosta": False, "ylilennot_jalkeen": 5, "viimeisin": "2026-10-10"}}
    out = tilanteet.detect("testi", current=[], keskeytykset=[o])
    t = [t for t in out if t["tyyppi"] == "muutos_keskeytyksen_jalkeen"]
    assert t and "6.10.2026" in t[0]["perusteet"][0] and "12 ha" in t[0]["perusteet"][1]
    assert "ennen määräaikaa" in t[0]["perusteet"][-1]
    assert tilanteet.detect("testi", current=[], keskeytykset=[dict(o, tila="ei_nakyvaa_muutosta")]) == []

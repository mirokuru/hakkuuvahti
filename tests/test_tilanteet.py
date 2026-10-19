import geopandas as gpd
import pandas as pd
from shapely.geometry import box

from hakkuuvahti import alerts, config, tilanteet


class _Area:
    name = "testi"
    bbox = (0, 0, 10000, 10000)
    crs = "EPSG:3067"
    role = "watch"
    out_dir = config.ROOT / "out" / "_ei_ole"


def _decl(rows):
    g = gpd.GeoDataFrame(rows, geometry=[r.pop("geom") for r in rows], crs=3067)
    g["saapui"] = pd.to_datetime(g["saapui"], utc=True)
    return g


def _setup(monkeypatch, vaihe, decl, current, permits_empty=True, muut=()):
    monkeypatch.setattr(config, "area", lambda n: _Area())
    monkeypatch.setattr(alerts, "projects_for", lambda a: [{"nimi": "Hanke", "vaihe": vaihe, "vaihe_teksti": vaihe}]
                        + [{"nimi": f"Muu {v}", "vaihe": v, "vaihe_teksti": v} for v in muut])
    monkeypatch.setattr(alerts, "declarations", lambda a: decl)
    monkeypatch.setattr(alerts, "permits", lambda a: gpd.GeoDataFrame(
        {"pvm": [], "luokka": [], "toimenpide": [], "ala": []}, geometry=[], crs=3067))
    return lambda sarja=None: {t["tyyppi"] for t in tilanteet.detect("testi", current=current, sarja=sarja)}


def _row(n, ha, geom, saapui="2026-02-01"):
    return {"FORESTUSEDECLARATIONNUMBER": n, "ha": ha, "CUTTINGPURPOSE": [5], "CUTTINGREALIZATIONPRACTICE": [],
            "saapui": saapui, "geom": geom}


def test_threshold_split_over_several_notifications(monkeypatch):
    decl = _decl([_row("a", 120, box(0, 0, 1000, 1200)), _row("b", 110, box(1100, 0, 2200, 1000))])
    kinds = _setup(monkeypatch, "kaavoitus", decl, [])
    assert "kynnys_useilla" in kinds()


def test_clearing_while_yva_open_and_no_permits(monkeypatch):
    decl = _decl([_row("a", 260, box(0, 0, 2000, 1300))])
    l4 = {"id": "x:4", "taso": 4, "pinta_alan_lahde": "havaittu", "pinta_ala_ha": 180.0, "pinta_ala_vali_ha": [120.0, 180.0],
          "tapahtuma_pvm": "2026-06-01", "korotukset": [], "prioriteetti": "korkea", "otsikko": "Lähestyy (Hanke)"}
    kinds = _setup(monkeypatch, "yva_vireilla", decl, [l4])
    got = kinds()
    assert {"raivaus_ennen_yva", "raivaus_ilman_lupaa"} <= got and "kynnys_useilla" not in got


def test_ordinary_followup_tips_do_not_count_as_clearing(monkeypatch):
    decl = _decl([_row("a", 30, box(0, 0, 500, 600))])
    tips = [{"id": f"x:2:{i}", "taso": 2, "pinta_alan_lahde": "havaittu", "pinta_ala_ha": 30.0, "prioriteetti": "seuranta",
             "tapahtuma_pvm": "2026-05-01", "korotukset": [], "otsikko": "t"} for i in range(3)]
    kinds = _setup(monkeypatch, "yva_vireilla", decl, tips)
    assert "raivaus_ennen_yva" not in kinds()


def test_nothing_when_yva_finished_and_small(monkeypatch):
    decl = _decl([_row("a", 30, box(0, 0, 500, 600))])
    kinds = _setup(monkeypatch, "yva_paattynyt", decl, [])
    assert kinds({"viikot": ["2026-05-01"], "vyohyke": [10.0]}) == set()


def _lupa(ennen):
    return {"id": "x:1b:a", "taso": 1, "tyyppi": "lupasignaali", "pinta_alan_lahde": "ilmoitettu", "pinta_ala_ha": None,
            "tapahtuma_pvm": "2025-12-03", "korotukset": ["yva_kesken", "hankevyohykkeella", "metsamaalla"],
            "prioriteetti": "seuranta" if ennen else "korkea", "ennen_hanketta": ennen, "otsikko": "Lupia (Hanke)",
            "kuvaus": "Lupia. Avoimesta luokituksesta ei näe."}


def test_permit_before_project_is_not_a_situation(monkeypatch):
    decl = _decl([_row("a", 3, box(0, 0, 100, 100))])
    assert "lupa_ennen_yva" in _setup(monkeypatch, "kaavoitus", decl, [_lupa(False)])()
    assert "lupa_ennen_yva" not in _setup(monkeypatch, "kaavoitus", decl, [_lupa(True)])()


def test_permit_not_situation_when_another_project_is_under_construction(monkeypatch):
    decl = _decl([_row("a", 3, box(0, 0, 100, 100))])
    assert "lupa_ennen_yva" not in _setup(monkeypatch, "esiselvitys", decl, [_lupa(False)], muut=["rakenteilla"])()
    assert "lupa_ennen_yva" in _setup(monkeypatch, "esiselvitys", decl, [_lupa(False)], muut=["kaavoitus"])()


def test_first_known_needs_dates_for_all_projects():
    assert alerts.first_known([{"ensimmainen_paatos": "2026-06-09"}, {"ensimmainen_paatos": "2026-06-16"}]) \
        == pd.Timestamp("2026-06-09", tz="UTC")
    assert alerts.first_known([{"ensimmainen_paatos": "2026-06-09"}, {"ensimmainen_paatos": None}]) is None
    assert alerts.first_known([]) is None


def test_first_known_ignores_later_decisions_in_retro_run():
    pr = [{"ensimmainen_paatos": "2026-06-09"}]
    assert alerts.first_known(pr, "2025-09-10") is None
    assert alerts.first_known(pr, "2026-10-13") == pd.Timestamp("2026-06-09", tz="UTC")


def test_no_clearing_before_yva_when_register_has_reasoned_conclusion(monkeypatch):
    decl = _decl([_row("a", 260, box(0, 0, 2000, 1300))])
    l4 = {"id": "x:4", "taso": 4, "pinta_alan_lahde": "havaittu", "pinta_ala_ha": 180.0, "pinta_ala_vali_ha": [120.0, 180.0],
          "tapahtuma_pvm": "2026-06-01", "korotukset": [], "prioriteetti": "korkea", "otsikko": "Lähestyy (Hanke)"}
    kinds = _setup(monkeypatch, "kaavoitus", decl, [l4])
    assert "raivaus_ennen_yva" in kinds()
    done = {"tila": "paattynyt", "paatelma_pvm": "2026-01-10", "teksti": "", "viimeisin": None}
    monkeypatch.setattr(alerts, "projects_for", lambda a: [{"nimi": "Hanke", "vaihe": "kaavoitus",
                                                             "vaihe_teksti": "kaavoitus", "yva": done}])
    got = {t["tyyppi"] for t in tilanteet.detect("testi", current=[l4])}
    assert "raivaus_ennen_yva" not in got and "kynnys_yva_tuntematon" not in got


def _titles(monkeypatch, vaihe, current, yva_tila=None):
    decl = _decl([_row("a", 3, box(0, 0, 100, 100))])
    _setup(monkeypatch, vaihe, decl, current)
    pr = {"nimi": "Hanke", "vaihe": vaihe, "vaihe_teksti": vaihe, "kunta": "Helsinki"}
    if yva_tila:
        pr["yva"] = {"tila": yva_tila}
    monkeypatch.setattr(alerts, "projects_for", lambda a: [pr])
    return {t["tyyppi"]: t["otsikko"] for t in tilanteet.detect("testi", current=current)}


def test_permit_title_says_yva_unknown_when_no_yva_records(monkeypatch):
    t = _titles(monkeypatch, "esiselvitys", [_lupa(False)])["lupa_ennen_yva"]
    assert "YVA:n tila ei tiedossa" in t and "päättymistä" not in t
    t = _titles(monkeypatch, "kaavoitus", [_lupa(False)], yva_tila="kaynnissa")["lupa_ennen_yva"]
    assert "ennen YVA:n päättymistä" in t


def test_permit_in_other_municipality_is_not_a_situation(monkeypatch):
    lupa = _lupa(False) | {"toinen_kunta": "Vantaa", "prioriteetti": "seuranta"}
    assert "lupa_ennen_yva" not in _titles(monkeypatch, "esiselvitys", [lupa])


def test_other_municipality_only_when_all_permits_elsewhere():
    projects = [{"kunta": "Helsinki"}]
    g = lambda *k: gpd.GeoDataFrame({"kunta": list(k)}, geometry=[box(0, 0, 1, 1)] * len(k), crs=3067)  # noqa: E731
    assert alerts._other_municipality(g("092"), projects) == "Vantaa"
    assert alerts._other_municipality(g("092", "091"), projects) is None
    assert alerts._other_municipality(g("091"), projects) is None
    assert alerts._other_municipality(g("092"), [{"kunta": "Tuntematon"}]) is None

import geopandas as gpd
import pandas as pd
from shapely.geometry import box

from hakkuuvahti import alerts, config

P = config.params()["alerts"]


class _Area:
    name = "testi"
    bbox = (0, 0, 10000, 10000)
    out_dir = config.ROOT / "out" / "_ei_ole"


def _decl(rows):
    g = gpd.GeoDataFrame(rows, geometry=[r.pop("geom") for r in rows], crs=3067)
    g["saapui"] = pd.to_datetime(g["saapui"], utc=True)
    return g


def _row(n, ha, purpose, geom, saapui="2026-01-27"):
    return {"FORESTUSEDECLARATIONNUMBER": n, "ha": ha, "CUTTINGPURPOSE": purpose,
            "CUTTINGREALIZATIONPRACTICE": [], "saapui": saapui, "geom": geom}


def test_level1_filters_small_luc_and_ordinary_forestry():
    d = _decl([
        _row("a", 120, [5], box(0, 0, 1000, 1200)),   # iso maankäyttömuodon muutos -> hälytys
        _row("b", 2, [5], box(2000, 0, 2100, 200)),     # pieni (tontti) -> ei
        _row("c", 30, [2], box(3000, 0, 3500, 600)),    # tavallinen uudistushakkuu -> ei
        _row("d", 60, [2], box(5000, 0, 5800, 750)),    # hyvin suuri tavallinen -> hälytys
    ])
    got = {a["id"].split(":")[-1] for a in alerts.level1(_Area, d, [], P, "2026-02-15")}
    assert got == {"a", "d"}


def test_level4_uses_union_so_overlaps_do_not_double_count():
    sq = box(0, 0, 1000, 1000)  # 100 ha
    d = _decl([_row("a", 100, [5], sq), _row("b", 100, [5], sq), _row("c", 70, [5], box(1000, 0, 1700, 1000))])
    out = alerts.level4(_Area, d, [{"vaihe": "yva_vireilla", "nimi": "X", "vaihe_teksti": "YVA vireillä"}],
                        P, "2026-02-15")
    assert len(out) == 1
    a = out[0]
    assert a["pinta_alan_lahde"] == "ilmoitettu" and abs(a["pinta_ala_ha"] - 170) < 0.1
    assert a["id"].endswith(":150") and "yva_kesken" in a["korotukset"]


def test_level4_separates_distant_groups():
    # kaksi 100 ha:n aluetta 5 km:n päässä toisistaan: kumpikaan ei yksin ylitä 150 ha
    d = _decl([_row("a", 100, [5], box(0, 0, 1000, 1000)), _row("b", 100, [5], box(6000, 0, 7000, 1000))])
    assert alerts.level4(_Area, d, [], P, "2026-02-15") == []

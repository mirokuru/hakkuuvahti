import json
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


def test_project_zone_from_declarations_and_register():
    from pyproj import Transformer

    lon, lat = Transformer.from_crs(3067, 4326, always_xy=True).transform(500000, 7000000)

    class A(_Area):
        bbox = (495000, 6995000, 505000, 7005000)
        crs = "EPSG:3067"

    d2 = _decl([_row("a", 100, [5], box(496000, 6996000, 497000, 6997000)),
                _row("b", 60, [2], box(503000, 7003000, 504000, 7004000))])
    z = alerts.project_zone(A, d2, [{"lat": lat, "lon": lon, "pinta_ala_ha": 100}], P)
    from shapely.geometry import Point

    assert z.contains(Point(496500, 6996500))           # maankäyttömuodon muutos -> vyöhykkeellä
    assert not z.contains(Point(503500, 7003500))       # tavallinen hakkuu -> ei
    assert z.contains(Point(500000, 7000000 + 1000))    # rekisterin piste + säde


def test_level2_counts_sensitive_change_inside_zone(tmp_path):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    class A(_Area):
        name = "t2"
        bbox = (0, 0, 2000, 2000)
        crs = "EPSG:3067"
        out_dir = tmp_path

    day = (np.datetime64("2026-04-10") - np.datetime64("1970-01-01")).astype(int)
    herkka = np.full((200, 200), np.nan, np.float32)
    herkka[20:50, 20:50] = day          # 9 ha vyöhykkeellä
    herkka[150:190, 150:190] = day      # 16 ha vyöhykkeen ulkopuolella
    with rasterio.open(tmp_path / "muutos.tif", "w", driver="GTiff", height=200, width=200, count=1,
                       dtype="float32", crs="EPSG:3067", transform=from_origin(0, 2000, 10, 10)) as dst:
        dst.write(herkka, 1)
        dst.set_band_description(1, "herkka_vahvistus_pvm")
    d = _decl([_row("a", 9, [5], box(200, 1500, 500, 1800))])
    out = alerts.level2(A, d, [], P, "2026-04-20")
    assert len(out) == 1 and abs(out[0]["pinta_ala_ha"] - 9) < 0.5
    assert alerts.level2(A, d, [], P, "2026-04-05") == []   # ennen muutosta


def _permits(rows):
    from shapely.geometry import Point
    g = gpd.GeoDataFrame([{k: v for k, v in r.items() if k != "xy"} for r in rows],
                         geometry=[Point(*r["xy"]) for r in rows], crs=3067)
    g["pvm"] = pd.to_datetime(g["pvm"], utc=True)
    g["tunnettu"] = g["pvm"] + pd.Timedelta(days=90)
    return g


def test_level1b_groups_permits_and_applies_thresholds():
    perm = _permits([
        {"xy": (1000, 1000), "pvm": "2025-06-04", "luokka": "02", "toimenpide": "01", "ala": 607.0, "avain": "a"},
        {"xy": (1100, 1000), "pvm": "2025-06-04", "luokka": "02", "toimenpide": "01", "ala": 607.0, "avain": "b"},
        {"xy": (8000, 8000), "pvm": "2025-06-04", "luokka": "02", "toimenpide": "01", "ala": 300.0, "avain": "c"},  # pieni
        {"xy": (5000, 1000), "pvm": "2025-06-04", "luokka": "05", "toimenpide": "01", "ala": 5000.0, "avain": "d"},  # pientalo
        {"xy": (1000, 8000), "pvm": "2025-08-01", "luokka": "03", "toimenpide": "08", "ala": 0.0, "avain": "e"},  # maisema
        {"xy": (3000, 3000), "pvm": "2024-06-04", "luokka": "02", "toimenpide": "01", "ala": 9000.0, "avain": "f"},  # vanha
    ])
    decl = _decl([_row("x", 1, [1], box(9900, 9900, 9950, 9950))])  # pieni harvennus, ei vyöhykettä
    area = _Area()
    area.crs = "EPSG:3067"
    out = alerts.level1b(area, perm, decl, [], P, "2026-01-01")
    kinds = sorted((a["tyyppi"], round(sum(1 for _ in a["todisteet"])), "maisemaa_muuttava_toimenpide" in a["korotukset"])
                   for a in out)
    assert kinds == [("lupasignaali", 1, True), ("lupasignaali", 2, False)]
    assert all("kiinteist" not in json.dumps(a) for a in out)


def test_level1b_on_open_land_is_followup(monkeypatch):
    perm = _permits([
        {"xy": (1000, 1000), "pvm": "2025-06-04", "luokka": "02", "toimenpide": "01", "ala": 1500.0, "avain": "a"},
        {"xy": (1100, 1000), "pvm": "2025-06-04", "luokka": "02", "toimenpide": "01", "ala": 1500.0, "avain": "b"},
    ])
    decl = _decl([_row("x", 1, [1], box(9900, 9900, 9950, 9950))])
    area = _Area()
    area.crs = "EPSG:3067"
    for forest, prio in (([False, False], "seuranta"), ([True, None], "korkea"), ([None, None], "korkea")):
        monkeypatch.setattr(alerts, "_was_forest", lambda *a, f=forest: f)
        (out,) = alerts.level1b(area, perm, decl, [], P, "2026-01-01")
        assert out["prioriteetti"] == prio


def test_level4_observed_says_exceeds_only_when_lower_bound_exceeds(monkeypatch):
    luc = _decl([_row("a", 60, [5], box(0, 0, 1000, 600))])
    area = _Area()
    area.crs = "EPSG:3067"
    cases = [((210, 250), "Ylittää"), ((190, 250), "Saattaa ylittää"), ((120, 160), "Lähestyy"), ((None, 230), "Saattaa ylittää")]
    for (lo, hi), word in cases:
        monkeypatch.setattr(alerts, "observed_range", lambda *a, lo=lo, hi=hi: (lo, hi, pd.Timestamp("2026-10-01")))
        obs = [x for x in alerts._level4_group(area, luc, [], P, "2026-10-12", 400, luc.crs)
               if x["pinta_alan_lahde"] == "havaittu"]
        assert obs[0]["otsikko"].startswith(word), (lo, hi, obs[0]["otsikko"])


def test_breakdown_separates_block_from_corridor(tmp_path):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from shapely.geometry import box as bx
    from shapely.ops import unary_union

    # 1 500 × 1 000 m tontti (150 ha) ja 4 km × 60 m käytävä (24 ha), kaikki raivattu 2026
    block, corr = bx(0, 0, 1500, 1000), bx(1500, 470, 5500, 530)
    tr = from_origin(0, 1000, 10, 10)
    conf = np.full((100, 560), np.nan, np.float32)
    from rasterio import features
    m = features.rasterize([(unary_union([block, corr]), 1)], out_shape=conf.shape, transform=tr).astype(bool)
    conf[m] = (pd.Timestamp("2026-06-01") - pd.Timestamp("1970-01-01")).days
    with rasterio.open(tmp_path / "muutos.tif", "w", driver="GTiff", width=560, height=100, count=2,
                       dtype="float32", crs=3067, transform=tr) as d:
        d.write(conf, 1)
        d.write(np.ones_like(conf), 2)
        d.descriptions = ("vahvistus_pvm", "metsa")
    a = _Area()
    a.out_dir = tmp_path
    bd = alerts.breakdown(a, unary_union([block, corr]), "2026-10-01", P)
    assert len(bd["lohkot"]) == 1
    assert abs(bd["lohkot"][0]["havaittu_ha"] - 150) < 3
    assert abs(bd["muut"]["havaittu_ha"] - 24) < 3
    t = alerts.breakdown_text(bd, "havaittu", P)
    assert "yhdellä yhtenäisellä" in t and "käytävillä" in t and "ilmoittajaa" in t


def test_level4_project_window_keeps_split_parts():
    # Pyhäjoki-tyyppinen pilkkominen: 120 ha 10/2024 ja 90 ha 2026. 24 kk:n ikkunassa vanha osa putoaa pois,
    # hankealueella (5 v) osat lasketaan yhteen.
    d = _decl([_row("a", 120, [5], box(0, 0, 1000, 1200), saapui="2024-10-11"),
               _row("b", 90, [5], box(1000, 0, 1900, 1000), saapui="2026-06-01")])
    asof = "2026-10-21"
    assert alerts.level4(_Area, d, [], P, asof) == []
    out = alerts.level4(_Area, d, [{"vaihe": "rakenteilla", "nimi": "X", "vaihe_teksti": "rakenteilla"}], P, asof)
    assert len(out) == 1 and out[0]["otsikko"].startswith("Ylittää") and abs(out[0]["pinta_ala_ha"] - 210) < 0.1


def test_exceeded_level4_is_kept_when_it_drops_out():
    from shapely.geometry import mapping

    g = mapping(box(24.0, 64.0, 24.1, 64.1))
    old = {"id": "x:4:ilmoitettu:a:200", "taso": 4, "pinta_alan_lahde": "ilmoitettu", "korotukset": ["ylittaa_200ha"],
           "geometria": g}
    approach = {**old, "id": "x:4:ilmoitettu:a:150", "korotukset": []}
    assert alerts._kept_level4([], [old, approach]) == [old]
    # Sama alue on yhä tasolla 4 (esim. pienempänä): uusi hälytys kertoo tilanteen, vanhaa ei toisteta
    now = {**old, "id": "x:4:ilmoitettu:b:150", "korotukset": []}
    assert alerts._kept_level4([now], [old]) == []
    # Havaittu ei korvaa ilmoitettua
    assert alerts._kept_level4([{**now, "pinta_alan_lahde": "havaittu"}], [old]) == [old]

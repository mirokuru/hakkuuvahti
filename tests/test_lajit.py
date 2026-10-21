import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, box, mapping

from hakkuuvahti import alerts, config, lajit

P = config.params()["lajit"]


class _Area:
    name = "testi"
    crs = "EPSG:3067"
    out_dir = config.ROOT / "out" / "_ei_ole"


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


def test_habitats_named_from_code_list_and_flags():
    d = gpd.GeoDataFrame({"FORESTUSEDECLARATIONNUMBER": ["a", "b", "c"], "AREA": [0.1, 0.5, 2.0],
                          "HABITATCODE": [1, 0, 0], "DETAILEDHABITATCODE": [623, None, None],
                          "OTHERHABITATCODE": [None, 640, None], "HABITATOPERATION": [None, None, None]},
                         geometry=[box(0, 0, 10, 10)] * 3, crs=3067)
    h = {x["ilmoitus"]: x for x in lajit.habitats(d)}
    assert set(h) == {"a", "b"}  # c: ei merkintää
    assert h["a"]["elinymparisto"] == "Noro" and h["a"]["metsalaki_10"] and h["a"]["vesilaki"]
    assert h["b"]["luontokohde"] == "Liito-oravan esiintymisalue" and h["b"]["korottava"] and not h["b"]["metsalaki_10"]


def test_annotate_habitat_on_alert_area_escalates(monkeypatch):
    sq = box(400000, 7000000, 401000, 7001000)
    d = gpd.GeoDataFrame({"FORESTUSEDECLARATIONNUMBER": ["1-2025-5005"], "AREA": [0.1], "HABITATCODE": [0],
                          "DETAILEDHABITATCODE": [None], "OTHERHABITATCODE": [640], "HABITATOPERATION": [None]},
                         geometry=[box(400100, 7000100, 400200, 7000200)], crs=3067)
    monkeypatch.setattr(lajit, "observations", lambda area: None)
    monkeypatch.setattr(alerts, "declarations_raw", lambda area: d)
    a = _alert("paperisignaali", sq)
    lajit.annotate(_Area, [a], P)
    assert a["korotukset"] == ["luontoarvo"]
    assert "Liito-oravan esiintymisalue (ilmoitus 1-2025-5005, kuvio 0,1 ha)" in a["luontoarvot"]["teksti"]
    assert "geometry" not in a["luontoarvot"]["elinymparistot"][0]
    assert a["luontoarvot"]["elinymparistot"][0]["sailyminen"]["tila"] == "ei_arvioitavissa"


def test_preserved_share_and_timing(tmp_path):
    import numpy as np

    from hakkuuvahti import change

    shape = (20, 20)
    forest = np.ones(shape, dtype="float32")
    conf = np.full(shape, np.nan, dtype="float32")
    conf[:10, :10] = (np.datetime64("2026-06-01") - np.datetime64("1970-01-01")).astype(int)  # 1 ha muuttunut
    grid = {"x": 400005 + 10 * np.arange(20), "y": 7000195 - 10 * np.arange(20)}  # pikselien keskipisteet
    change.write_geotiff(tmp_path / "muutos.tif", {"vahvistus_pvm": conf, "metsa": forest}, grid, "EPSG:3067")

    class A(_Area):
        out_dir = tmp_path

    k = [{"ilmoitus": "x", "ha": 1.0, "saapui": "2026-07-13", "geometry": box(400000, 7000100, 400100, 7000200)},
         {"ilmoitus": "y", "ha": 1.0, "saapui": "2026-07-13", "geometry": box(400100, 7000000, 400200, 7000100)}]
    lajit.preserved(A, k, P)
    assert k[0]["sailyminen"]["tila"] == "muuttunut" and k[0]["sailyminen"]["ennen_ilmoitusta_osuus"] == 1.0
    assert k[1]["sailyminen"]["tila"] == "ei_muutosta"


def test_habitat_alerts_outside_existing_alerts(tmp_path):
    import numpy as np

    from hakkuuvahti import change

    shape = (20, 20)
    conf = np.full(shape, np.nan, dtype="float32")
    conf[:10, :] = (np.datetime64("2026-03-01") - np.datetime64("1970-01-01")).astype(int)  # pohjoispuoli muuttunut
    grid = {"x": 400005 + 10 * np.arange(20), "y": 7000195 - 10 * np.arange(20)}
    change.write_geotiff(tmp_path / "muutos.tif", {"vahvistus_pvm": conf, "metsa": np.ones(shape, "float32")},
                         grid, "EPSG:3067")

    class A(_Area):
        out_dir = tmp_path
        bbox = (400000, 7000000, 400200, 7000200)

    d = gpd.GeoDataFrame({"FORESTUSEDECLARATIONNUMBER": ["a", "b", "c"], "AREA": [0.5, 0.5, 0.5],
                          "HABITATCODE": [1, 1, 1], "DETAILEDHABITATCODE": [614, 618, 618],
                          "OTHERHABITATCODE": [None] * 3, "HABITATOPERATION": [None] * 3,
                          "CUTTINGPURPOSE": [1, 5, 1], "CUTTINGREALIZATIONPRACTICE": [5, 9, 3],
                          "DECLARATIONARRIVALDATE": ["2026-01-10"] * 3},
                         geometry=[box(400000, 7000150, 400100, 7000200),   # a: muuttunut, ei hälytystä alla
                                   box(400100, 7000150, 400200, 7000200),   # b: muuttunut, mutta hälytyksen alla
                                   box(400000, 7000000, 400100, 7000050)],  # c: ei muutosta
                         crs=3067)
    current = [_alert("paperisignaali", box(400100, 7000100, 400200, 7000200))]
    got = lajit.habitat_alerts(A, current, d, None, P)
    assert [a["id"] for a in got] == ["testi:L:a"]
    a = got[0]
    assert a["tyyppi"] == "luontokohde" and a["prioriteetti"] == "seuranta" and "lähde" in a["otsikko"]
    assert "avohakkuu" in a["kuvaus"] and a["tapahtuma_pvm"] == "2026-03-01"
    assert "kuvio_puuton" not in a["korotukset"]  # ei S2-välimuistia -> ei puuttomuusarviota

    # Puuton uusimmassa kuvassa -> merkintä, prioriteetti ei muutu; harvennukselta näyttävä mainitaan
    for share, puuton in ((0.8, True), (0.05, False)):
        def fake(area, mask, ref, share=share):
            t = mask.copy()
            t[tuple(np.argwhere(mask)[int(share * mask.sum()):].T)] = False
            return t, pd.Timestamp("2026-10-10")
        lajit._treeless, orig = fake, lajit._treeless
        try:
            a = lajit.habitat_alerts(A, current, d, None, P)[0]
        finally:
            lajit._treeless = orig
        assert a["prioriteetti"] == "seuranta" and ("kuvio_puuton" in a["korotukset"]) == puuton
        assert "10.10.2026" in a["kuvaus"] and ("harvennus" in a["kuvaus"]) == (not puuton)


def test_registry_merged_with_declaration_and_alert_without_declaration(tmp_path):
    import numpy as np

    from hakkuuvahti import change

    shape = (20, 20)
    conf = np.full(shape, np.nan, dtype="float32")
    conf[:10, :] = (np.datetime64("2026-03-01") - np.datetime64("1970-01-01")).astype(int)
    grid = {"x": 400005 + 10 * np.arange(20), "y": 7000195 - 10 * np.arange(20)}
    change.write_geotiff(tmp_path / "muutos.tif", {"vahvistus_pvm": conf, "metsa": np.ones(shape, "float32")},
                         grid, "EPSG:3067")
    reg = gpd.GeoDataFrame({"id": ["habitat.1", "habitat.2"], "SPECIALFEATURECODE": [623, 540], "AREA": [0.5, 0.5]},
                           geometry=[box(400000, 7000150, 400100, 7000200),   # noro, ei ilmoitusta, muuttunut
                                     box(400100, 7000150, 400200, 7000200)],  # sama kuin ilmoituskuvio b
                           crs=3067)
    reg.to_file(tmp_path / "ref.gpkg", layer=lajit.REKISTERI, driver="GPKG")

    class A(_Area):
        out_dir = cache_dir = tmp_path
        bbox = (400000, 7000000, 400200, 7000200)

    d = gpd.GeoDataFrame({"FORESTUSEDECLARATIONNUMBER": ["b"], "AREA": [0.5], "HABITATCODE": [7],
                          "DETAILEDHABITATCODE": [540], "OTHERHABITATCODE": [None], "HABITATOPERATION": [None],
                          "CUTTINGPURPOSE": [1], "CUTTINGREALIZATIONPRACTICE": [5],
                          "DECLARATIONARRIVALDATE": ["2026-01-10"]},
                         geometry=[box(400100, 7000150, 400200, 7000200)], crs=3067)
    hab = lajit.all_habitats(A, d)
    assert [(h["ilmoitus"], h.get("rekisteri", False), h.get("rekisterissa", False)) for h in hab] == [
        ("b", False, True), (None, True, False)]
    assert hab[1]["elinymparisto"] == "Noro" and hab[1]["vesilaki"] and hab[1]["ilmoitukset"] == []
    got = {a["id"]: a for a in lajit.habitat_alerts(A, [], d, None, P)}
    assert set(got) == {"testi:L:R1", "testi:L:b"}
    a = got["testi:L:R1"]
    # Ilmoitus b rajautuu kohteeseen: ei korotusta ei_ilmoitusta, mutta maininta viereisestä ilmoituksesta
    assert "ei_ilmoitusta" not in a["korotukset"] and "rekisterin luontokohde" in a["otsikko"]
    assert "ei ole tarkastelujakson aineistossa metsänkäyttöilmoitusta; viereiselle kuviolle on ilmoitus b" in a["kuvaus"]
    a = {x["id"]: x for x in lajit.habitat_alerts(A, [], d.iloc[:0], None, P)}["testi:L:R1"]
    assert "ei_ilmoitusta" in a["korotukset"]

    # Pieni kuvio, jonka sisäosassa ei ole tarpeeksi pikseleitä: ei omaa hälytystä (reunavaikutus)
    gpd.GeoDataFrame({"id": ["habitat.3"], "SPECIALFEATURECODE": [623], "AREA": [0.06]},
                     geometry=[box(400000, 7000170, 400030, 7000190)], crs=3067).to_file(
        tmp_path / "ref.gpkg", layer=lajit.REKISTERI, driver="GPKG")
    assert lajit.habitat_alerts(A, [], d.iloc[:0], None, P) == []

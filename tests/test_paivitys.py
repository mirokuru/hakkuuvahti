from hakkuuvahti import config, paivitys


def _setup(monkeypatch, tmp_path, areas, manual):
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(paivitys, "WATCH", tmp_path / "watchlist")
    monkeypatch.setattr(config, "all_areas", lambda: areas)
    monkeypatch.setattr(config, "_yaml", lambda name: {"areas": manual})
    (tmp_path / "watchlist").mkdir()
    for name in areas:
        (tmp_path / "cache" / name / "s2").mkdir(parents=True)


def test_only_fully_fetched_areas_are_updated(monkeypatch, tmp_path):
    areas = {"muhos": {}, "valmis": {}, "kesken": {}, "tyhja": {}, "kontrolli": {"role": "negative"}}
    _setup(monkeypatch, tmp_path, areas, manual={"muhos": {}, "kontrolli": {}})
    for name in ("muhos", "valmis", "kesken", "kontrolli"):
        (tmp_path / "cache" / name / "s2" / "2026-09.nc").touch()
    (tmp_path / "watchlist" / "valmis.fetched").touch()
    # kesken: ensihaku käynnissä (ei .fetched), tyhja: ei välimuistia, kontrolli: negatiivinen
    assert paivitys.areas() == ["muhos", "valmis"]

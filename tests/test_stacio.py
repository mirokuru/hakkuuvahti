from datetime import datetime
from types import SimpleNamespace

import numpy as np
import pandas as pd
import xarray as xr

from hakkuuvahti import stacio


def _item(id_, day, hour=10):
    return SimpleNamespace(id=id_, datetime=datetime(2026, 10, day, hour))


class Fake:
    """STAC-valehaku: arvo = kohteiden määrä päivältä, jotta päivän korvautuminen näkyy."""

    def __init__(self, items):
        self.items, self.loaded = items, []

    def search(self, m):
        return list(self.items)

    def load(self, m, items):
        self.loaded.append(sorted(i.id for i in items))
        days = sorted({i.datetime.date() for i in items})
        n = [sum(i.datetime.date() == d for i in items) for d in days]
        ds = xr.Dataset({"v": (("time", "y"), np.array([[k, k] for k in n], np.float32))},
                        coords={"time": pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(hours=10) for d in days]),
                                "y": [0, 1]})
        ds.v.encoding.update(dtype="int16", _FillValue=-32768)
        return ds


def _run(tmp_path, fake):
    return stacio.cached_monthly(tmp_path / "s2", "2026-10-01", "2026-10-31", fake.search, fake.load)


def _values(tmp_path):
    with xr.open_dataset(tmp_path / "s2" / "2026-10.nc") as ds:
        v = ds.v.isel({d: 0 for d in ds.v.dims if d != "time"})
        return {str(t)[:10]: float(x) for t, x in zip(ds.time.values, v.values)}


def test_only_new_days_are_loaded(monkeypatch, tmp_path):
    monkeypatch.setattr(stacio, "check_storage", lambda p: None)
    fake = Fake([_item("a", 1), _item("b", 5)])
    _run(tmp_path, fake)
    assert fake.loaded == [["a", "b"]]

    _run(tmp_path, fake)  # ei uusia kohteita: ei latausta
    assert len(fake.loaded) == 1

    fake.items += [_item("c", 9)]
    _run(tmp_path, fake)
    assert fake.loaded[-1] == ["c"]
    assert _values(tmp_path) == {"2026-10-01": 1, "2026-10-05": 1, "2026-10-09": 1}


def test_late_tile_replaces_whole_day(monkeypatch, tmp_path):
    monkeypatch.setattr(stacio, "check_storage", lambda p: None)
    fake = Fake([_item("a", 1), _item("b", 5)])
    _run(tmp_path, fake)
    fake.items += [_item("b2", 5, hour=11)]  # toinen tiili samalta päivältä julkaistaan myöhemmin
    _run(tmp_path, fake)
    assert fake.loaded[-1] == ["b", "b2"]
    assert _values(tmp_path) == {"2026-10-01": 1, "2026-10-05": 2}


def test_without_seen_file_month_is_fetched_whole(monkeypatch, tmp_path):
    """Vanhat välimuistit (ennen seen-tiedostoja): ensimmäinen päivitys hakee kuukauden kokonaan."""
    monkeypatch.setattr(stacio, "check_storage", lambda p: None)
    fake = Fake([_item("a", 1), _item("b", 5)])
    _run(tmp_path, fake)
    (tmp_path / "s2" / "2026-10.seen.json").unlink()
    _run(tmp_path, fake)
    assert fake.loaded == [["a", "b"], ["a", "b"]]


class FakeCrs(Fake):
    """Kuten oikea haku: rio.write_crs lisää spatial_ref-koordinaatin, joka tallentuu tiedostoon muuttujana."""

    def load(self, m, items):
        import rioxarray  # noqa: F401

        ds = super().load(m, items).expand_dims(x=[0, 1], axis=2)  # x ja y: muuttujat saavat grid_mapping-määreen
        ds.v.encoding.update(dtype="int16", _FillValue=-32768)
        return ds.rio.write_crs("EPSG:3067")


def test_merge_with_crs_coordinate(monkeypatch, tmp_path):
    # Espoo ja Muhos 10/2026: "{'spatial_ref'} is a coordinate in some datasets but not others"
    monkeypatch.setattr(stacio, "check_storage", lambda p: None)
    fake = FakeCrs([_item("a", 1)])
    _run(tmp_path, fake)
    fake.items += [_item("b", 5)]
    _run(tmp_path, fake)
    assert _values(tmp_path) == {"2026-10-01": 1, "2026-10-05": 1}

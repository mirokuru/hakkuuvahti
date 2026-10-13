import numpy as np
import pandas as pd
import pytest

from hakkuuvahti import pysyvyys

DAY = (pd.Timestamp("2025-02-10") - pd.Timestamp("1970-01-01")).days


def _summers(monkeypatch, ndvi_by_year, bsi_by_year):
    def fake(area_name, year):
        if year not in ndvi_by_year:
            return None
        shape = (60, 60)
        return np.full(shape, ndvi_by_year[year], np.float32), np.full(shape, bsi_by_year[year], np.float32)
    monkeypatch.setattr(pysyvyys, "summer", fake)


@pytest.fixture
def patch():
    m = np.zeros((60, 60), bool)
    m[10:50, 10:50] = True  # 16 ha
    day = np.where(m, DAY, np.nan)
    return m, day


def test_regrowing_clearcut_is_not_persistent(monkeypatch, patch):
    _summers(monkeypatch, {2024: 0.80, 2025: 0.55, 2026: 0.65}, {2024: -0.3, 2025: 0.05, 2026: -0.05})
    assert pysyvyys.assess("x", *patch, "2026-10-01") is None


def test_bare_ground_is_persistent_already_first_summer(monkeypatch, patch):
    _summers(monkeypatch, {2024: 0.80, 2025: 0.15}, {2024: -0.3, 2025: 0.2})
    r = pysyvyys.assess("x", *patch, "2025-10-01")
    assert r["syy"] == "paljas" and r["kesa"] == 2025


def test_no_recovery_needs_second_summer(monkeypatch, patch):
    _summers(monkeypatch, {2024: 0.80, 2025: 0.33, 2026: 0.32}, {2024: -0.3, 2025: 0.05, 2026: 0.05})
    assert pysyvyys.assess("x", *patch, "2025-10-01") is None       # yksi kesä: ei voi vielä sanoa
    assert pysyvyys.assess("x", *patch, "2026-08-15") is None       # kesä 2026 kesken
    assert pysyvyys.assess("x", *patch, "2026-10-01")["syy"] == "ei_palautumista"


def test_already_built_site_is_ignored(monkeypatch, patch):
    # metsämaskissa mukana jo ennen muutosta paljas kenttä (Muhos, Vaala)
    _summers(monkeypatch, {2024: 0.15, 2025: 0.13, 2026: 0.14}, {2024: 0.2, 2025: 0.2, 2026: 0.2})
    assert pysyvyys.assess("x", *patch, "2026-10-01") is None

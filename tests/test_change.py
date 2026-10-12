import numpy as np
import pandas as pd

from hakkuuvahti.baseline import robust_stats, zscores
from hakkuuvahti.change import EPOCH, confirm


def _d(s):
    return np.datetime64(s)


def test_confirm_needs_two_observations_within_window():
    shape = (1, 3)
    events = [
        (_d("2026-03-01"), np.array([[True, True, False]])),
        (_d("2026-03-10"), np.array([[True, False, False]])),   # pikseli 0 vahvistuu
        (_d("2026-08-01"), np.array([[False, True, True]])),    # pikseli 1: ikkuna umpeutui -> uusi ehdokas
    ]
    r = confirm(events, 90, shape)
    day = lambda s: int((np.datetime64(s, "D") - EPOCH).astype(int))
    assert r["first"][0, 0] == day("2026-03-01")
    assert r["confirm"][0, 0] == day("2026-03-10")
    assert r["confirm"][0, 1] == -1 and r["confirm"][0, 2] == -1


def test_confirm_same_day_does_not_self_confirm():
    t = _d("2026-03-01")
    r = confirm([(t, np.array([[True]])), (t, np.array([[True]]))], 90, (1, 1))
    assert r["confirm"][0, 0] == -1


def test_robust_stats_floor():
    med, std, n = robust_stats(np.ones((5, 2)), min_std=0.05)
    assert np.allclose(med, 1) and np.allclose(std, 0.05) and (n == 5).all()


def test_zscores_uses_only_previous_years():
    times = pd.DatetimeIndex(["2024-07-01", "2024-07-15", "2024-08-01", "2025-07-01"])
    vals = np.array([0.8, 0.82, 0.78, 0.3], dtype=np.float32)[:, None]
    group = np.array(["growing"] * 4)
    z = zscores(vals, times, group, min_std=0.03, min_obs=3, baseline_years=3)
    assert np.isnan(z[:3]).all()          # 2024: ei pohjatasoa
    assert z[3, 0] < -10                   # 2025: selvä pudotus

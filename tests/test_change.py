import numpy as np
import pandas as pd

from hakkuuvahti.baseline import apply_stats, robust_stats, year_stats, zscores
from hakkuuvahti.change import EPOCH, confirm


def _d(s):
    return np.datetime64(s)


def _day(s):
    return int((np.datetime64(s, "D") - EPOCH).astype(int))


def _ev(t, flags, valid=None):
    f = np.array([flags])
    return (_d(t), f, np.ones_like(f) if valid is None else np.array([valid]))


def test_confirm_needs_persistent_flags():
    events = [
        _ev("2026-04-01", [True, True]),
        _ev("2026-04-05", [True, False]),
        _ev("2026-04-09", [True, True]),    # pikseli 0: 3/3 liputettu -> vahvistuu
        _ev("2026-04-13", [False, False]),
        _ev("2026-04-17", [False, True]),   # pikseli 1: 3/5 = 0.6, mutta välissä hylätty
    ]
    r = confirm(events, 90, (1, 2), n_min=3, ratio=0.6)
    assert r["first"][0, 0] == _day("2026-04-01")
    assert r["confirm"][0, 0] == _day("2026-04-09")
    assert r["confirm"][0, 1] == -1


def test_confirm_ignores_invalid_observations():
    # pilvinen (kelvoton) havainto ei laimenna osuutta
    events = [
        _ev("2026-05-01", [True]),
        _ev("2026-05-03", [False], [False]),
        _ev("2026-05-05", [True]),
        _ev("2026-05-08", [True]),
    ]
    r = confirm(events, 90, (1, 1), n_min=3, ratio=0.6)
    assert r["confirm"][0, 0] == _day("2026-05-08")


def test_confirm_same_day_does_not_self_confirm():
    r = confirm([_ev("2026-03-01", [True])] * 3, 90, (1, 1), n_min=3)
    assert r["confirm"][0, 0] == -1


def test_confirm_window_expires():
    events = [_ev("2026-01-01", [True]), _ev("2026-01-05", [True]), _ev("2026-06-01", [True])]
    r = confirm(events, 90, (1, 1), n_min=3)
    assert r["confirm"][0, 0] == -1


def test_robust_stats_floor():
    med, std, n = robust_stats(np.ones((5, 2)), min_std=0.05)
    assert np.allclose(med, 1) and np.allclose(std, 0.05) and (n == 5).all()


def test_zscores_uses_only_previous_years():
    times = pd.DatetimeIndex(["2024-07-01", "2024-07-15", "2024-08-01", "2025-07-01"])
    vals = np.array([0.8, 0.82, 0.78, 0.3], dtype=np.float32)[:, None]
    group = np.array(["growing"] * 4)
    z = zscores(vals, times, group, min_std=0.03, min_obs=3, baseline_years=3)
    z2 = zscores(vals, times, group, min_std=0.03, min_obs=3, baseline_years=3, min_years=2)
    assert np.isnan(z2).all()             # vain yksi pohjavuosi -> ei pisteytetä
    assert np.isnan(z[:3]).all()          # 2024: ei pohjatasoa
    assert z[3, 0] < -10                   # 2025: selvä pudotus


def test_snow_only_flags_do_not_confirm():
    f, v = np.array([[True]]), np.array([[True]])
    snow = [(_d(t), f, v, np.array([[False]])) for t in ("2026-02-01", "2026-02-05", "2026-02-09", "2026-02-13")]
    assert confirm(snow, 90, (1, 1), n_min=3)["confirm"][0, 0] == -1
    melt = snow + [(_d("2026-04-15"), f, v, np.array([[True]]))]
    assert confirm(melt, 90, (1, 1), n_min=3)["confirm"][0, 0] == _day("2026-04-15")


def test_dense_insensitive_s1_does_not_dilute_s2():
    # S2 liputtaa joka kerta, S1 ei koskaan mutta havaintoja on paljon -> S2 yksin vahvistaa
    t, n = np.array([[True]]), np.array([[False]])
    ev = []
    for day in range(1, 13):
        ev.append((_d(f"2026-05-{day:02d}"), n, t, True, 1))  # S1: kelvollinen, ei liputusta
        if day % 4 == 1:
            ev.append((_d(f"2026-05-{day:02d}"), t, t, True, 0))  # S2: liputus
    assert confirm(ev, 90, (1, 1), n_min=3)["confirm"][0, 0] == _day("2026-05-09")


def test_s2_and_s1_together_confirm():
    t = np.array([[True]])
    ev = [(_d("2026-04-01"), t, t, True, 0), (_d("2026-04-02"), t, t, True, 1), (_d("2026-04-03"), t, t, True, 1)]
    assert confirm(ev, 90, (1, 1), n_min=3)["confirm"][0, 0] == _day("2026-04-03")


def test_speckle_filter_ignores_nan():
    from hakkuuvahti.change import speckle_filter

    a = np.full((1, 5, 5), -15.0, np.float32)
    a[0, 2, 2] = np.nan
    out = speckle_filter(a, 3)
    assert np.isnan(out[0, 2, 2]) and np.allclose(out[0, 0, 0], -15.0, atol=1e-4)


def test_confirm_resumes_from_checkpoint():
    """Inkrementaalinen ajo: tarkistuspisteestä jatkettu vahvistus = yhdellä kertaa laskettu."""
    rng = np.random.default_rng(1)
    shape = (20, 20)
    days = pd.date_range("2026-03-01", "2026-10-10", freq="3D")
    ev = [(np.datetime64(d), rng.random(shape) < 0.35, rng.random(shape) < 0.9, bool(rng.random() < 0.8),
           int(rng.random() < 0.6)) for d in days]
    cp = _day("2026-09-01")
    whole = confirm(ev, 60, shape, n_min=3, checkpoint=cp)
    first = confirm([e for e in ev if e[0] < np.datetime64("2026-09-01")], 60, shape, n_min=3, checkpoint=cp)
    rest = confirm([e for e in ev if e[0] >= np.datetime64("2026-09-01")], 60, shape, n_min=3,
                   state=first["checkpoint"])
    assert (whole["confirm"] >= 0).sum() > 10
    for k in ("first", "confirm", "nflag"):
        assert np.array_equal(whole[k], rest[k])


def test_saved_baseline_gives_same_scores():
    rng = np.random.default_rng(2)
    times = pd.DatetimeIndex(pd.date_range("2023-04-01", "2026-10-01", freq="9D"))
    times = times[~times.month.isin([11, 12, 1])]
    vals = rng.normal(0.8, 0.05, (len(times), 6, 6)).astype(np.float32)
    vals[rng.random(vals.shape) < 0.2] = np.nan
    group = np.where(times.month.isin([6, 7, 8]), "summer", "other")
    kw = dict(min_obs=5, baseline_years=3, min_years=2)
    z = zscores(vals, times, group, 0.03, **kw)
    stats = year_stats(vals, times, group, 0.03, kw["min_obs"], kw["baseline_years"], 2026, kw["min_years"])
    now = times.year == 2026
    z_inc = apply_stats(vals[now], group[now], stats)
    assert np.isfinite(z_inc).any()
    assert np.array_equal(z[now], z_inc, equal_nan=True)

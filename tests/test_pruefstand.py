"""Tests fuer analysis/pruefstand.py mit kuenstlichen Ganglinien.

Sie brauchen kein GEMS-GER und laufen in Sekunden. Sie halten fest, was die
Verfahren koennen und was nicht, damit eine spaetere Aenderung das nicht
unbemerkt verschiebt.
"""

import pytest

# Die Verfahren brauchen die Analyse-Abhaengigkeiten (pip install -e ".[analysis]").
# Ohne sie werden diese Tests uebersprungen statt die ganze Suite abzubrechen.
np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")
ps = pytest.importorskip("pruefstand")

DATES = pd.date_range("1991-01-07", "2022-12-26", freq="7D")
TE = np.asarray(DATES >= ps.TEST_FROM)
HIST = np.asarray(DATES.year <= ps.HIST_TO_YEAR)
DTE = DATES[TE]


def ar1(rng, n_rows, n, phi=0.9, sd=1.0):
    e = rng.normal(0, sd * np.sqrt(1 - phi**2), (n_rows, n))
    out = np.zeros_like(e)
    for t in range(n):
        out[:, t] = (out[:, t - 1] * phi if t else 0) + e[:, t]
    return out


def region(rng, n_wells=30, n_factors=2):
    """Messnetz mit gemeinsamen Faktoren plus eigenem Rauschen je Messstelle."""
    F = ar1(rng, n_factors, len(DATES), phi=0.97) * 3
    L = rng.normal(0, 1, (n_wells, n_factors))
    return 50 + L @ F + ar1(rng, n_wells, len(DATES), phi=0.9, sd=0.5)


def test_week_grid_matches_gems_ger():
    assert len(DATES) == 1669 and TE.sum() == 521 and HIST.sum() == 1148


def test_official_nse_matches_definition():
    rng = np.random.default_rng(0)
    G = region(rng, 5)
    P = G[:, TE] + rng.normal(0, 0.3, (5, TE.sum()))
    mu = G[:, HIST].mean(1, keepdims=True)
    expect = 1 - ((P - G[:, TE]) ** 2).sum(1) / ((G[:, TE] - mu) ** 2).sum(1)
    np.testing.assert_allclose(ps.official_nse(G, P, TE, HIST), expect)


def test_stable_components_find_the_planted_factors():
    rng = np.random.default_rng(1)
    G = region(rng, 40, n_factors=2)
    Z = (G - G[:, HIST].mean(1, keepdims=True)) / G[:, HIST].std(1, keepdims=True)
    comp, _ = ps.stable_components(Z[:, HIST], rng, n_sub=30)
    assert list(comp) == [0, 1]


def test_linear_shortcut_equals_recomputation():
    """Ein Signal im Testfenster wirkt linear.

    e + s fuer (b) und (d), e + (I-H)s fuer (c).
    """
    rng = np.random.default_rng(2)
    G = region(rng, 25)
    members = np.arange(25)
    comp = np.array([0, 1])
    base = ps.region_generators(G, TE, HIST, members, comp)
    S = -0.4 * ps.signal_shapes(DTE, 150, "sprung")
    G2 = G.copy()
    G2[3, TE] += S
    new = ps.region_generators(G2, TE, HIST, members, comp)[3]
    old = base[3]
    np.testing.assert_allclose(new["e_b"], old["e_b"] + S, atol=1e-9)
    np.testing.assert_allclose(new["e_d"], old["e_d"] + S, atol=1e-9)
    absorbed = old["A"] @ (old["Xte"].T @ S)
    np.testing.assert_allclose(new["e_c"], old["e_c"] + S - absorbed, atol=1e-9)


def test_signal_shapes_start_at_onset_and_are_normalised():
    for kind in ps.TYPES:
        sh = ps.signal_shapes(DTE, 200, kind)
        assert sh[:200].max() == 0 and sh.max() == pytest.approx(1.0)


def test_cusum_protocol_variant_loses_power_with_strength():
    """Die Protokollfassung schaetzt die Streuung unter dem Signal (bekannter Fehler)."""
    rng = np.random.default_rng(3)
    E = ar1(rng, 400, len(DTE), phi=0.9, sd=0.3)
    S = -2.0 * ps.signal_shapes(DTE, 260, "sprung")
    y_seg = ps.score_cusum(E, "segment")[0]
    y_pro = ps.score_cusum(E, "protokoll")[0]
    x_seg = ps.score_cusum(E + S, "segment")[0]
    x_pro = ps.score_cusum(E + S, "protokoll")[0]
    assert ps.auc(x_seg, y_seg) > 0.95
    assert ps.auc(x_pro, y_pro) < ps.auc(x_seg, y_seg)


def test_saison_years_cover_hydrological_years_2013_to_2022():
    assert list(ps.saison_years(DTE)) == list(range(2013, 2023))


def test_saison_score_finds_summer_drawdown_but_not_a_step():
    rng = np.random.default_rng(4)
    E = ar1(rng, 400, len(DTE), phi=0.9, sd=0.3)
    y, _ = ps.score_saison(E, DTE)
    summer = -1.0 * ps.signal_shapes(DTE, 260, "sommer")
    step = -1.0 * ps.signal_shapes(DTE, 260, "sprung")
    assert ps.auc(ps.score_saison(E + summer, DTE)[0], y) > 0.9
    assert ps.auc(ps.score_saison(E + step, DTE)[0], y) < 0.65


def test_saison_score_dates_the_first_affected_year():
    rng = np.random.default_rng(5)
    E = ar1(rng, 200, len(DTE), phi=0.9, sd=0.1)
    onset = int(np.searchsorted(DTE, pd.Timestamp("2017-01-02")))
    S = np.tile(-1.0 * ps.signal_shapes(DTE, onset, "sommer"), (200, 1))
    _, k = ps.score_saison(E + S, DTE)
    true = ps.saison_true_year(S, DTE)
    assert set(true) == {2017}
    assert np.mean(k == 2017) > 0.9


def test_bias_correction_removes_a_level_dependent_offset():
    rng = np.random.default_rng(6)
    u = rng.normal(0, 1, (300, 100))
    e = -0.2 * (u < -1) + rng.normal(0, 0.05, u.shape)
    edges, med = ps.fit_bias(u, e)
    corrected = e - ps.apply_bias(u, edges, med)
    assert abs(np.median(corrected[u < -1])) < 0.02

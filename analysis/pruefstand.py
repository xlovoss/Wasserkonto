"""Pruefstand: eingeschleuste Absenkungen in GEMS-GER finden.

Protokoll: docs/PRUEFSTAND.md. Kurz:

- Wirte: CNN-Test-NSE >= 0,5, nicht auf der bisherigen Kandidatenliste,
  Hydrogeologischer Raum mit mindestens 20 Messstellen.
- Signale (nur Absenkungen) im Testfenster 2013-2022: Sprung, Trend,
  Sommerabsenkung, Beginn zufaellig 2015-2020, Staerke als Varianzverhaeltnis.
- Residuengeber: CNN (single_median), PCA-Referenz ausserhalb der Stichprobe,
  PCA-Referenz wie Lehr & Lischeid (2020), Regionsmedian.
- Scores: Abweichungsmass und CUSUM-Bruchstatistik mit AR(1)-Korrektur.
- Masse: AUC, Trefferquote bei 5 % Fehlalarm, Beginnfehler, Bootstrap.
- Tiefstand-Bias des CNN aus der Vorhersage gelernt und abgezogen.

Abweichungen vom Protokoll (Begruendung in docs/PRUEFSTAND.md): PCA-Ladungen
einmal je Raum, Zielmessstelle aus den Komponentenwerten herausgerechnet;
CUSUM zusaetzlich mit Streuung nach Segmentabzug, weil die Protokollfassung
die Streuung unter dem Signal schaetzt; Nachbarkorrektur der CNN-Residuen
nachtraeglich ergaenzt.

Eingaben:
    --npz          Wochenmatrix aus GEMS-GER v5 (ids, dates, GWL, ...)
    --predictions  median_predictions.csv.gz aus dem Supplement
    --perf         model_performance_single.csv
    --static       static_features_MW_1toMW_3207.csv
    --candidates   anomaly_candidates_single.csv aus well_screening.py
"""

from __future__ import annotations

import argparse
import os

import numpy as np
import pandas as pd

SEED = 20261207
TEST_FROM = pd.Timestamp("2013-01-07")
TEST_TO = pd.Timestamp("2022-12-26")
HIST_TO_YEAR = 2012
ONSET_FROM = pd.Timestamp("2015-01-05")
ONSET_TO = pd.Timestamp("2020-12-28")
STRENGTHS = (0.01, 0.03, 0.1, 0.3, 1.0)
TYPES = ("sprung", "trend", "sommer", "frueh")   # "frueh": Nachtrag 1, hinten angehaengt
SOMMER_WEEKS = (22, 39)
FRUEH_WEEKS = (14, 30)
SOMMER_TAU = 6.0
SAISON_SPLITS = (2015, 2021)   # erstes "Nachher"-Jahr des Saisontests
SAISON_MIN_WEEKS = 13
MIN_REGION = 20
NSE_MIN = 0.5
N_SUB = 100
STABLE_R2 = 0.9
N_BOOT = 1000
FPR = 0.05
N_BINS = 20
N_FOLDS = 5


# --------------------------------------------------------------------------
# Daten

def load_inputs(npz, predictions, perf, static, candidates):
    z = np.load(npz, allow_pickle=False)
    ids = z["ids"].astype(str)
    dates = pd.to_datetime(z["dates"])
    G = np.asarray(z["GWL"], dtype=float)
    te = np.asarray((dates >= TEST_FROM) & (dates <= TEST_TO))
    hist = np.asarray(dates.year <= HIST_TO_YEAR)

    p = pd.read_csv(predictions, usecols=["ID", "Date", "single_median"],
                    float_precision="round_trip")
    p["Date"] = pd.to_datetime(p["Date"])
    piv = p.pivot(index="ID", columns="Date", values="single_median")
    piv = piv.reindex(index=ids, columns=dates[te])
    P = piv.to_numpy(float)

    st = pd.read_csv(static, index_col=0).set_index("MW_ID").reindex(ids)
    agency = st.Operator.str.extract(r"\(([^)]+)\)$")[0].fillna(st.Operator.str[:18])
    sc = pd.read_csv(perf, sep=None, engine="python").set_index("ID").reindex(ids)
    cand = set(pd.read_csv(candidates).MW_ID)

    meta = pd.DataFrame({
        "ID": ids, "agency": agency.to_numpy(), "hyraum": st.HYRAUM_HD.to_numpy(),
        "nse_kit": sc.NSE.to_numpy(float), "cand_alt": [i in cand for i in ids],
    })
    return ids, dates, G, P, te, hist, meta


def official_nse(G, P, te, hist):
    obs = G[:, te]
    mu = G[:, hist].mean(axis=1, keepdims=True)
    return 1.0 - ((P - obs) ** 2).sum(1) / ((obs - mu) ** 2).sum(1)


def select_hosts(meta, nse_own):
    n_region = meta.groupby("hyraum").ID.transform("size")
    meta = meta.assign(nse=nse_own, n_region=n_region)
    host = (meta.nse >= NSE_MIN) & (~meta.cand_alt) & (meta.n_region >= MIN_REGION)
    return meta.assign(host=host.to_numpy())


# --------------------------------------------------------------------------
# PCA-Referenz nach Lehr & Lischeid (2020)

def _best_r2(ref, cand):
    """Hoechstes quadriertes Korrelationsmass von ref mit einer Spalte von cand."""
    rc = ref - ref.mean()
    cc = cand - cand.mean(0)
    num = (rc @ cc) ** 2
    den = (rc @ rc) * (cc ** 2).sum(0)
    return float(np.max(num / np.where(den > 0, den, np.inf)))


def _top_svd(A, k, rng, n_iter=4):
    """Fuehrende k Singulaervektoren, randomisiert (Halko et al. 2011)."""
    Q = A @ rng.standard_normal((A.shape[1], k + 10))
    for _ in range(n_iter):
        Q, _ = np.linalg.qr(A @ (A.T @ Q))
    Q, _ = np.linalg.qr(Q)
    Ub, s, Vt = np.linalg.svd(Q.T @ A, full_matrices=False)
    return (Q @ Ub)[:, :k], s[:k], Vt[:k]


def stable_components(Zh, rng, n_sub=N_SUB):
    """Indizes der stabilen Komponenten einer Region (Zeilen Messstellen, Spalten Wochen)."""
    n_w, n_t = Zh.shape
    U, s, Vt = np.linalg.svd(Zh, full_matrices=False)
    lam = s ** 2 / n_t                        # Eigenwerte der Korrelationsmatrix
    cand = np.flatnonzero(lam > 1.0)
    if len(cand) == 0:
        return np.array([0]), lam
    m = min(len(s), len(cand) + 3)
    r2_t = np.zeros((n_sub, len(cand)))
    r2_s = np.zeros((n_sub, len(cand)))
    for b in range(n_sub):
        rows = rng.choice(n_w, int(round(0.7 * n_w)), replace=False)
        _, _, Vt_b = _top_svd(Zh[rows], m, rng)
        cols = rng.choice(n_t, int(round(0.7 * n_t)), replace=False)
        U_b, _, _ = _top_svd(Zh[:, cols], m, rng)
        for j, c in enumerate(cand):
            r2_t[b, j] = _best_r2(Vt[c], Vt_b[:m].T)
            r2_s[b, j] = _best_r2(U[:, c], U_b[:, :m])
    ok = (np.median(r2_t, 0) > STABLE_R2) & (np.median(r2_s, 0) > STABLE_R2)
    idx = cand[ok]
    return (idx if len(idx) else np.array([0])), lam


def region_generators(G, te, hist, members, comp_idx):
    """Residuen (b), (c), (d) fuer alle Messstellen einer Region.

    Gibt je Messstelle ein dict mit e_b, e_c, e_d (Testfenster, Meter) und
    den Matrizen fuer die lineare Signaluebertragung von (c) zurueck.
    """
    mu = G[members][:, hist].mean(1, keepdims=True)
    sd = G[members][:, hist].std(1, keepdims=True)
    Z = (G[members] - mu) / sd
    # Ladungen einmal je Region aus 1991-2012. Fuer die Zielmessstelle wird ihr
    # eigener Beitrag aus den Komponentenwerten herausgerechnet, so geht ihre
    # Reihe (und ein Signal im Testfenster) nie in die Referenz ein. Eine eigene
    # PCA je Zielmessstelle war bei Raeumen mit vielen hundert Messstellen zu
    # langsam (siehe docs/PRUEFSTAND.md, Abweichungen vom Protokoll).
    U, s, Vt = np.linalg.svd(Z[:, hist], full_matrices=False)
    k_idx = comp_idx[comp_idx < U.shape[1]]
    Uk = U[:, k_idx]
    F_all = Z.T @ Uk                                  # Komponentenwerte 1991-2022
    out = {}
    for pos, w in enumerate(members):
        others = np.delete(np.arange(len(members)), pos)
        Zo = Z[others]
        F = F_all - np.outer(Z[pos], Uk[pos])
        X = np.column_stack([np.ones(len(F)), F])
        y = G[w]
        cb, *_ = np.linalg.lstsq(X[hist], y[hist], rcond=None)
        cc, *_ = np.linalg.lstsq(X, y, rcond=None)
        Xte = X[te]
        A = Xte @ np.linalg.pinv(X.T @ X)            # fuer (I - H)s im Testfenster
        med = np.median(Zo[:, te], axis=0)
        out[w] = {
            "e_b": y[te] - Xte @ cb,
            "e_c": y[te] - Xte @ cc,
            "e_d": (Z[pos, te] - med) * sd[pos, 0],
            "A": A, "Xte": Xte, "k": len(k_idx),
        }
    return out


# --------------------------------------------------------------------------
# Signale

def signal_shapes(dates_te, onset_idx, kind):
    n = len(dates_te)
    t = np.arange(n)
    if kind == "sprung":
        return (t >= onset_idx).astype(float)
    if kind == "trend":
        return np.clip((t - onset_idx) / (n - 1 - onset_idx), 0, None)
    if kind in ("sommer", "frueh"):
        w0, w1 = SOMMER_WEEKS if kind == "sommer" else FRUEH_WEEKS
        week = dates_te.isocalendar().week.to_numpy()
        pump = ((week >= w0) & (week <= w1) & (t >= onset_idx)).astype(float)
        k = np.exp(-1.0 / SOMMER_TAU)
        out = np.zeros(n)
        for i in range(n):
            out[i] = (out[i - 1] * k if i else 0.0) + (1 - k) * pump[i]
        return out / out.max() if out.max() > 0 else out
    raise ValueError(kind)


def make_signals(G, te, dates, hosts, rng):
    """Signalfaelle: dict (typ, staerke) -> (S [n_host x 521], onset [n_host], a [n_host])."""
    dte = dates[te]
    lo = int(np.searchsorted(dte, ONSET_FROM))
    hi = int(np.searchsorted(dte, ONSET_TO))
    var_y = G[hosts][:, te].var(1)
    cases = {}
    for kind in TYPES:
        for r in STRENGTHS:
            on = rng.integers(lo, hi + 1, size=len(hosts))
            S = np.zeros((len(hosts), te.sum()))
            a = np.zeros(len(hosts))
            for j, o in enumerate(on):
                sh = signal_shapes(dte, o, kind)
                a[j] = np.sqrt(r * var_y[j] / sh.var())
                S[j] = -a[j] * sh
            cases[(kind, r)] = (S, on, a)
    return cases


# --------------------------------------------------------------------------
# Scores und Masse

def score_abw(E, var_hist):
    return (E ** 2).mean(1) / var_hist


def score_cusum(E, mode="segment"):
    """CUSUM-Bruchstatistik und geschaetzter Beginn.

    mode="protokoll": phi und sigma aus dem zentrierten Residuum, wie im
    Protokoll festgelegt. Damit wird die Streuung unter der Alternative
    geschaetzt: ein Sprung macht das Residuum stark autokorreliert, sigma_LR
    waechst und die Statistik sinkt, je staerker das Signal ist.
    mode="segment" (Abweichung vom Protokoll, siehe docs/PRUEFSTAND.md):
    phi und sigma aus dem Residuum nach Abzug der beiden Segmentmittel vor und
    nach dem geschaetzten Bruch.
    """
    Ec = E - E.mean(1, keepdims=True)
    C = np.cumsum(Ec, 1)
    k = np.abs(C).argmax(1)
    if mode == "protokoll":
        R = Ec
    else:
        n = E.shape[1]
        t = np.arange(n)[None, :]
        after = t > k[:, None]
        m1 = np.where(~after, E, 0).sum(1) / np.maximum((~after).sum(1), 1)
        m2 = np.where(after, E, 0).sum(1) / np.maximum(after.sum(1), 1)
        R = E - np.where(after, m2[:, None], m1[:, None])
    phi = (R[:, 1:] * R[:, :-1]).sum(1) / (R ** 2).sum(1)
    phi = np.clip(phi, -0.99, 0.99)
    sig_lr = np.sqrt(R.var(1) * (1 + phi) / (1 - phi))
    stat = np.abs(C).max(1) / (sig_lr * np.sqrt(E.shape[1]))
    return stat, k


def hydro_halves(dates_te):
    """Hydrologisches Jahr (Nov-Okt) und Sommerhalbjahr (Mai-Okt) je Woche."""
    m = np.asarray(dates_te.month)
    hy = np.asarray(dates_te.year) + (m >= 11)
    summer = (m >= 5) & (m <= 10)
    return hy, summer


def saison_years(dates_te):
    """Hydrologische Jahre mit mindestens SAISON_MIN_WEEKS Wochen je Halbjahr."""
    hy, summer = hydro_halves(dates_te)
    ok = [y for y in np.unique(hy)
          if (summer & (hy == y)).sum() >= SAISON_MIN_WEEKS and (~summer & (hy == y)).sum() >= SAISON_MIN_WEEKS]
    return np.array(ok)


def saison_differences(E, dates_te):
    """D_y = Mittel Sommerhalbjahr minus Mittel Winterhalbjahr, je Zeile und hydrologischem Jahr."""
    hy, summer = hydro_halves(dates_te)
    years = saison_years(dates_te)
    D = np.empty((E.shape[0], len(years)))
    for j, y in enumerate(years):
        D[:, j] = E[:, summer & (hy == y)].mean(1) - E[:, ~summer & (hy == y)].mean(1)
    return D, years


def score_saison(E, dates_te):
    """Saisontest (Nachtrag 1): einseitiger Max-t-Test auf einen tieferen Sommer nach dem Bruch.

    Gibt den Score und das geschaetzte erste betroffene hydrologische Jahr zurueck.
    """
    D, years = saison_differences(E, dates_te)
    best = np.full(len(D), -np.inf)
    k_best = np.full(len(D), -1)
    for k in range(SAISON_SPLITS[0], SAISON_SPLITS[1] + 1):
        b, a = years < k, years >= k
        n1, n2 = b.sum(), a.sum()
        if n1 < 2 or n2 < 2:
            continue
        mb, ma = D[:, b].mean(1), D[:, a].mean(1)
        ss = ((D[:, b] - mb[:, None]) ** 2).sum(1) + ((D[:, a] - ma[:, None]) ** 2).sum(1)
        sp = np.sqrt(ss / (n1 + n2 - 2))
        t = (mb - ma) / (np.maximum(sp, 1e-12) * np.sqrt(1 / n1 + 1 / n2))
        upd = t > best
        best[upd], k_best[upd] = t[upd], k
    return best, k_best


def saison_true_year(S, dates_te):
    """Erstes hydrologisches Jahr, dessen Sommer-Mittel des Signals >= 10 % seines Maximums ist."""
    hy, summer = hydro_halves(dates_te)
    years = saison_years(dates_te)
    M = np.column_stack([-S[:, summer & (hy == y)].mean(1) for y in years])
    reached = M >= 0.1 * M.max(1, keepdims=True)  # noqa: SIM300
    first = np.argmax(reached, axis=1)
    return years[first]


def auc(x, y):
    """P(x > y) + 0,5 P(x = y), x Signal, y Kontrolle."""
    allv = np.concatenate([x, y])
    ranks = pd.Series(allv).rank().to_numpy()
    rx = ranks[: len(x)].sum()
    return (rx - len(x) * (len(x) + 1) / 2) / (len(x) * len(y))


def metrics(x, y, onset=None, onset_hat=None, rng=None, n_boot=N_BOOT, unit="wochen"):
    thr = np.quantile(y, 1 - FPR)
    res = {"auc": auc(x, y), "tpr": float((x > thr).mean()), "thr": float(thr)}
    if onset is not None:
        hit = x > thr
        err = np.abs(onset_hat[hit] - onset[hit])
        res[f"onset_err_{unit}"] = float(np.median(err)) if hit.any() else np.nan
        if unit == "jahre":
            res["onset_exakt"] = float((err == 0).mean()) if hit.any() else np.nan
    if rng is not None:
        n = len(x)
        a_b, t_b = np.empty(n_boot), np.empty(n_boot)
        for b in range(n_boot):
            i = rng.integers(0, n, n)
            a_b[b] = auc(x[i], y[i])
            t_b[b] = (x[i] > np.quantile(y[i], 1 - FPR)).mean()
        res.update(auc_lo=np.quantile(a_b, .025), auc_hi=np.quantile(a_b, .975),
                   tpr_lo=np.quantile(t_b, .025), tpr_hi=np.quantile(t_b, .975))
    return res


# --------------------------------------------------------------------------
# Tiefstand-Bias

def fit_bias(u, e_sd):
    edges = np.quantile(u.ravel(), np.linspace(0, 1, N_BINS + 1))
    edges[0], edges[-1] = -np.inf, np.inf
    b = np.clip(np.digitize(u.ravel(), edges) - 1, 0, N_BINS - 1)
    med = np.array([np.median(e_sd.ravel()[b == k]) for k in range(N_BINS)])
    return edges, med


def apply_bias(u, edges, med):
    b = np.clip(np.digitize(u, edges) - 1, 0, N_BINS - 1)
    return med[b]


# --------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--npz", required=True)
    ap.add_argument("--predictions", required=True)
    ap.add_argument("--perf", required=True)
    ap.add_argument("--static", required=True)
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--output", default=os.environ.get("WK_OUT", "output"))
    args = ap.parse_args()
    run(args.npz, args.predictions, args.perf, args.static, args.candidates, args.output)


def _neighbour_residuals(Esd_all, sd_hist, meta, regions):
    """CNN-Residuum minus Median der CNN-Residuen der uebrigen Messstellen im Raum.

    Nachtraeglich ergaenzt, nicht im Protokoll (docs/PRUEFSTAND.md).
    """
    out = np.full_like(Esd_all, np.nan)
    for reg in regions:
        members = np.flatnonzero((meta.hyraum == reg).to_numpy())
        R = Esd_all[members]
        for pos, w in enumerate(members):
            out[w] = (R[pos] - np.median(np.delete(R, pos, axis=0), axis=0)) * sd_hist[w]
    return out


def run(npz, predictions, perf, static, candidates, output, verbose=True):
    ids, dates, G, P, te, hist, meta = load_inputs(npz, predictions, perf, static, candidates)
    nse = official_nse(G, P, te, hist)
    meta = select_hosts(meta, nse)
    hosts = np.flatnonzero(meta.host.to_numpy())
    dte = dates[te]
    if verbose:
        print(f"Wirte: {len(hosts)} von {len(ids)}; NSE-Abweichung zur KIT-Datei max "
              f"{np.nanmax(np.abs(nse - meta.nse_kit)):.1e}")

    # Residuengeber (b), (c), (d) fuer alle Messstellen in Raeumen >= MIN_REGION
    rng = np.random.default_rng(SEED)
    regions = meta.loc[meta.n_region >= MIN_REGION, "hyraum"].unique()
    gen, kinfo = {}, {}
    for reg in regions:
        members = np.flatnonzero((meta.hyraum == reg).to_numpy())
        mu = G[members][:, hist].mean(1, keepdims=True)
        sd = G[members][:, hist].std(1, keepdims=True)
        comp, lam = stable_components(((G[members] - mu) / sd)[:, hist], rng)
        kinfo[reg] = {"n": len(members), "kaiser": int((lam > 1).sum()), "stabil": len(comp),
                      "stabil_idx": ",".join(map(str, comp)),
                      "var_stabil": round(float(lam[comp].sum() / lam.sum()), 3)}
        gen.update(region_generators(G, te, hist, members, comp))

    E_a = G[:, te] - P
    var_hist = G[:, hist].var(1)
    mu_hist = G[:, hist].mean(1)
    sd_hist = G[:, hist].std(1)
    U_all = (P - mu_hist[:, None]) / sd_hist[:, None]
    Esd_all = E_a / sd_hist[:, None]

    # Signale
    cases = make_signals(G, te, dates, hosts, np.random.default_rng(SEED + 1))

    # Tiefstand-Bias: Korrektur ueber die Vorhersage, messstellenweise kreuzvalidiert
    folds = np.random.default_rng(SEED + 3).integers(0, N_FOLDS, len(hosts))
    corr_host = np.zeros((len(hosts), te.sum()))
    for f in range(N_FOLDS):
        tr, ts = hosts[folds != f], hosts[folds == f]
        edges, med = fit_bias(U_all[tr], Esd_all[tr])
        corr_host[folds == f] = apply_bias(U_all[ts], edges, med) * sd_hist[ts, None]
    edges_all, med_all = fit_bias(U_all[hosts], Esd_all[hosts])
    corr_all = apply_bias(U_all, edges_all, med_all) * sd_hist[:, None]
    E_nb_all = _neighbour_residuals(Esd_all, sd_hist, meta, regions)

    base = {
        "cnn": E_a[hosts],
        "cnn_korr": E_a[hosts] - corr_host,
        "cnn_nachbar": E_nb_all[hosts],
        "pca_oos": np.array([gen[w]["e_b"] for w in hosts]),
        "pca_lehr": np.array([gen[w]["e_c"] for w in hosts]),
        "regionsmedian": np.array([gen[w]["e_d"] for w in hosts]),
    }
    vh = var_hist[hosts]
    obs = G[hosts][:, te]
    q10 = np.quantile(obs, .1, axis=1, keepdims=True)
    low = obs <= q10

    rng_b = np.random.default_rng(SEED + 2)
    rng_s = np.random.default_rng(SEED + 4)   # Nachtrag 1: eigener Strom fuer neue Zeilen
    true_year = {key: saison_true_year(S, dte) for key, (S, on, a) in cases.items()}
    rows, diag = [], []
    for g, E0 in base.items():
        y_abw = score_abw(E0, vh)
        y_pro, _ = score_cusum(E0, "protokoll")
        y_sai, _ = score_saison(E0, dte)
        y_seg, k_seg = score_cusum(E0, "segment")
        thr_seg = np.quantile(y_seg, 1 - FPR)
        yrs = dte[k_seg[y_seg > thr_seg]].year
        diag.append({"geber": g,
                     "bias_tiefdezil_m": float(np.median([(-E0[i][low[i]]).mean() for i in range(len(E0))])),
                     "bias_alle_m": float(np.median((-E0).mean(1))),
                     "fehlalarme_cusum": int((y_seg > thr_seg).sum()),
                     "anteil_fehlalarme_2018_2020": float(np.isin(yrs, [2018, 2019, 2020]).mean())})
        for (kind, r), (S, on, a) in cases.items():
            if g == "pca_lehr":
                D = np.array([S[j] - gen[w]["A"] @ (gen[w]["Xte"].T @ S[j]) for j, w in enumerate(hosts)])
            else:
                D = S
            E1 = E0 + D
            common = {"geber": g, "signal": kind, "staerke": r,
                      "a_median_m": float(np.median(a)), "a_q25_m": float(np.quantile(a, .25)),
                      "a_q75_m": float(np.quantile(a, .75)), "n": len(hosts)}
            x_pro, oh_pro = score_cusum(E1, "protokoll")
            x_seg, oh_seg = score_cusum(E1, "segment")
            x_sai, oh_sai = score_saison(E1, dte)
            rr = rng_b if kind in ("sprung", "trend", "sommer") else rng_s
            rows.append({**common, "score": "abweichung", **metrics(score_abw(E1, vh), y_abw, rng=rr)})
            rows.append({**common, "score": "cusum_protokoll", **metrics(x_pro, y_pro, on, oh_pro, rng=rr)})
            rows.append({**common, "score": "cusum_segment", **metrics(x_seg, y_seg, on, oh_seg, rng=rr)})
            rows.append({**common, "score": "saison",
                         **metrics(x_sai, y_sai, true_year[(kind, r)], oh_sai, rng=rng_s, unit="jahre")})
    res = pd.DataFrame(rows)
    diag = pd.DataFrame(diag)

    # Echte Kandidaten auf allen Messstellen
    gens_all = {"cnn_korr": E_a - corr_all, "cnn_nachbar": E_nb_all}
    nan = np.full(te.sum(), np.nan)
    for key, col in (("pca_oos", "e_b"), ("pca_lehr", "e_c"), ("regionsmedian", "e_d")):
        gens_all[key] = np.array([gen[i][col] if i in gen else nan for i in range(len(ids))])
    cand = meta[["ID", "agency", "hyraum", "nse", "host", "cand_alt"]].rename(
        columns={"nse": "nse_cnn", "host": "wirt", "cand_alt": "kandidat_alt"}).copy()
    for g, E in gens_all.items():
        thr_abw = np.quantile(score_abw(base[g], vh), 1 - FPR)
        thr_cus = np.quantile(score_cusum(base[g], "segment")[0], 1 - FPR)
        ok = ~np.isnan(E).any(1)
        sa = np.full(len(ids), np.nan)
        sc_ = np.full(len(ids), np.nan)
        oh = np.full(len(ids), -1)
        sa[ok] = score_abw(E[ok], var_hist[ok])
        s2, k2 = score_cusum(E[ok], "segment")
        sc_[ok], oh[ok] = s2, k2
        cand[f"{g}_abw"], cand[f"{g}_cusum"] = sa, sc_
        cand[f"{g}_flag_abw"], cand[f"{g}_flag_cusum"] = sa > thr_abw, sc_ > thr_cus
        cand[f"{g}_beginn"] = np.where(oh >= 0, dte[np.clip(oh, 0, None)].strftime("%Y-%m-%d"), "")
    fam = {"modell": ["cnn_korr"], "pca": ["pca_oos", "pca_lehr"], "region": ["regionsmedian"]}
    for f, gs in fam.items():
        cand[f"fam_{f}"] = cand[[f"{g}_flag_{s}" for g in gs for s in ("abw", "cusum")]].any(axis=1)
        cand[f"fam_{f}_bruch"] = cand[[f"{g}_flag_cusum" for g in gs]].any(axis=1)
    cand["n_familien"] = cand[[f"fam_{f}" for f in fam]].sum(axis=1)
    cand["datierbar"] = cand[[f"fam_{f}_bruch" for f in fam]].any(axis=1)
    cand["kandidat_neu"] = (cand.n_familien >= 2) & cand.datierbar

    # Saison-Kandidaten (Nachtrag 1)
    fam_s = {"modell": "cnn_nachbar", "pca": "pca_oos", "region": "regionsmedian"}
    for g in fam_s.values():
        thr = np.quantile(score_saison(base[g], dte)[0], 1 - FPR)
        E = gens_all[g]
        ok = ~np.isnan(E).any(1)
        sc_, kk = np.full(len(ids), np.nan), np.full(len(ids), -1)
        s2, k2 = score_saison(E[ok], dte)
        sc_[ok], kk[ok] = s2, k2
        cand[f"{g}_saison"] = sc_
        cand[f"{g}_flag_saison"] = sc_ > thr
        cand[f"{g}_saison_jahr"] = np.where(kk > 0, kk, np.nan)
    flags_s = cand[[f"{g}_flag_saison" for g in fam_s.values()]]
    cand["n_familien_saison"] = flags_s.sum(axis=1)
    cand["saison_kandidat"] = cand.n_familien_saison >= 2
    yrs = cand[[f"{g}_saison_jahr" for g in fam_s.values()]].where(flags_s.to_numpy())
    cand["saison_jahr_median"] = yrs.median(axis=1)

    def onset_med(r):
        d = [pd.Timestamp(r[f"{g}_beginn"]) for g in ("cnn_korr", "pca_oos", "pca_lehr", "regionsmedian")
             if r[f"{g}_flag_cusum"] and r[f"{g}_beginn"]]
        return pd.Series(d).median().date().isoformat() if d else ""
    cand["beginn_median"] = cand.apply(onset_med, axis=1)

    os.makedirs(output, exist_ok=True)
    res.to_csv(os.path.join(output, "pruefstand_ergebnisse.csv"), index=False)
    diag.to_csv(os.path.join(output, "pruefstand_bias_fehlalarme.csv"), index=False)
    cand.to_csv(os.path.join(output, "kandidaten_alle.csv"), index=False)
    cand[cand.kandidat_neu].to_csv(os.path.join(output, "kandidaten_konsens.csv"), index=False)
    cand[cand.saison_kandidat].to_csv(os.path.join(output, "kandidaten_saison.csv"), index=False)
    pd.DataFrame(kinfo).T.rename_axis("hyraum").to_csv(os.path.join(output, "pruefstand_pca_regionen.csv"))
    if verbose:
        print(diag.round(3).to_string(index=False))
        print(f"Konsens-Kandidaten: {int(cand.kandidat_neu.sum())}, Saison-Kandidaten: {int(cand.saison_kandidat.sum())}")
    return {"res": res, "diag": diag, "cand": cand, "kinfo": kinfo}


if __name__ == "__main__":
    main()

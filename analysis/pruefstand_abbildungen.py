"""Abbildungen zum Pruefstand (docs/PRUEFSTAND.md).

erkennungskurven.png  Trefferquote bei 5 % Fehlalarm ueber der Signalstaerke,
                      je Signaltyp und Score, Linien je Residuengeber.
saisontest.png        Trefferquote des Saisontests je Signaltyp (Nachtrag 1).
tiefstand_bias.png    Residuum ueber vorhergesagtem und beobachtetem Stand,
                      Anteil der Fehlalarme mit Bruch in 2018-2020.

Liest die Ausgaben von pruefstand.py (--results) und fuer die Bias-Abbildung
dieselben Eingaben wie pruefstand.py.
"""

from __future__ import annotations

import argparse
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pruefstand as ps  # noqa: E402

plt.rcParams.update({"font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titlelocation": "left", "legend.frameon": False,
                     "savefig.dpi": 400, "savefig.bbox": "tight"})
KOMMA = FuncFormatter(lambda v, p: f"{v:g}".replace(".", ",").replace("-", "−"))
GEB = {"cnn": ("CNN-Residuum", "#1b4f8a"), "cnn_nachbar": ("CNN minus Nachbarn", "#d4790c"),
       "pca_oos": ("PCA-Referenz", "#2a9d8f"), "pca_lehr": ("PCA wie Lehr & Lischeid", "#8fbfb7"),
       "regionsmedian": ("Regionsmedian", "#8a8a8a")}
SIG = {"sprung": "Sprung", "trend": "Trend", "sommer": "Sommerabsenkung"}
SC = {"abweichung": "Abweichungsmaß", "cusum_segment": "CUSUM-Bruchtest"}


def letter(ax, s):
    ax.text(-0.18, 1.02, s, transform=ax.transAxes, fontweight="bold", fontsize=10, va="bottom")


def erkennungskurven(res, path):
    fig, axes = plt.subplots(2, 3, figsize=(7.2, 4.6), sharex=True, sharey=True)
    for r, sc in enumerate(SC):
        for c, sg in enumerate(SIG):
            ax = axes[r, c]
            for g, (lab, col) in GEB.items():
                d = res[(res.geber == g) & (res.score == sc) & (res.signal == sg)].sort_values("staerke")
                ax.fill_between(d.staerke, d.tpr_lo, d.tpr_hi, color=col, alpha=0.15, lw=0)
                ax.plot(d.staerke, d.tpr, color=col, lw=1.8 if g == "cnn" else 1.1, marker="o", ms=2.5, label=lab)
            ax.axhline(ps.FPR, color="0.5", lw=0.7, ls="--")
            ax.set_xscale("log")
            ax.set_xticks([0.01, 0.1, 1])
            ax.set_xticklabels(["0,01", "0,1", "1"])
            ax.set_ylim(0, 1.02)
            ax.margins(x=0.04)
            ax.yaxis.set_major_formatter(KOMMA)
            if r == 0:
                ax.set_title(SIG[sg])
            if c == 0:
                ax.set_ylabel(f"{SC[sc]}\nTrefferquote")
            if r == 1:
                ax.set_xlabel("Signalstärke (Varianzverhältnis)")
    axes[1, 2].legend(*axes[0, 0].get_legend_handles_labels(), loc="upper left", handlelength=1.4)
    for ax, s in zip(axes.flat, "abcdef"):
        letter(ax, s)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def saisontest(res, path):
    sig = {"sommer": "Sommerabsenkung", "frueh": "Frühe Entnahme", "sprung": "Sprung", "trend": "Trend"}
    fig, axes = plt.subplots(1, 4, figsize=(7.2, 2.6), sharey=True)
    for ax, (sg, tt) in zip(axes, sig.items()):
        for g, (lab, col) in GEB.items():
            d = res[(res.geber == g) & (res.score == "saison") & (res.signal == sg)].sort_values("staerke")
            ax.fill_between(d.staerke, d.tpr_lo, d.tpr_hi, color=col, alpha=0.15, lw=0)
            ax.plot(d.staerke, d.tpr, color=col, lw=1.8 if g == "cnn_nachbar" else 1.1, marker="o", ms=2.5, label=lab)
        ref = res[(res.geber == "cnn") & (res.score == "abweichung") & (res.signal == sg)].sort_values("staerke")
        ax.plot(ref.staerke, ref.tpr, color="black", lw=1.0, ls=":", label="zum Vergleich: CNN-Abweichungsmaß")
        ax.axhline(ps.FPR, color="0.5", lw=0.7, ls="--")
        ax.set_xscale("log")
        ax.set_xticks([0.01, 0.1, 1])
        ax.set_xticklabels(["0,01", "0,1", "1"])
        ax.set_ylim(0, 1.02)
        ax.margins(x=0.04)
        ax.yaxis.set_major_formatter(KOMMA)
        ax.set_title(tt)
        ax.set_xlabel("Signalstärke")
    axes[0].set_ylabel("Saisontest\nTrefferquote")
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.02), handlelength=1.6)
    for ax, s in zip(axes, "abcd"):
        letter(ax, s)
    fig.tight_layout(rect=(0, 0.15, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def tiefstand_bias(inputs, diag, path):
    ids, dates, G, P, te, hist, meta = ps.load_inputs(*inputs)
    nse = ps.official_nse(G, P, te, hist)
    meta = ps.select_hosts(meta, nse)
    hosts = np.flatnonzero(meta.host.to_numpy())
    E_a = G[:, te] - P
    mu, sd = G[:, hist].mean(1), G[:, hist].std(1)
    U = (P - mu[:, None]) / sd[:, None]
    Esd = E_a / sd[:, None]
    folds = np.random.default_rng(ps.SEED + 3).integers(0, ps.N_FOLDS, len(hosts))
    corr = np.zeros((len(hosts), te.sum()))
    for f in range(ps.N_FOLDS):
        tr, ts = hosts[folds != f], hosts[folds == f]
        edges, med = ps.fit_bias(U[tr], Esd[tr])
        corr[folds == f] = ps.apply_bias(U[ts], edges, med) * sd[ts, None]
    regions = meta.loc[meta.n_region >= ps.MIN_REGION, "hyraum"].unique()
    E_nb = ps._neighbour_residuals(Esd, sd, meta, regions)[hosts]
    sdh, muh = sd[hosts][:, None], mu[hosts][:, None]
    z_obs = (G[hosts][:, te] - muh) / sdh
    u = U[hosts]
    R = {"cnn": (-E_a[hosts] / sdh, "CNN-Residuum", "#1b4f8a"),
         "cnn_korr": (-(E_a[hosts] - corr) / sdh, "korrigiert über Vorhersage", "#7aa6d6"),
         "cnn_nachbar": (-E_nb / sdh, "CNN minus Nachbarn", "#d4790c")}

    def binned(x, y, nb=20):
        e = np.quantile(x.ravel(), np.linspace(0, 1, nb + 1))
        b = np.clip(np.digitize(x.ravel(), e) - 1, 0, nb - 1)
        return (np.array([np.median(x.ravel()[b == k]) for k in range(nb)]),
                np.array([np.median(y.ravel()[b == k]) for k in range(nb)]))

    fig, axes = plt.subplots(1, 3, figsize=(6.4, 2.9), gridspec_kw={"width_ratios": [1, 1, 0.95]})
    for i, (xv, xl, tt) in enumerate([(u, "Vorhergesagter Stand (z)", "Korrektur über die Vorhersage"),
                                      (z_obs, "Beobachteter Stand (z)", "Tiefe Stände überschätzt")]):
        ax = axes[i]
        for g, (y, lab, col) in R.items():
            bx, by = binned(xv, y)
            ax.plot(bx, by, color=col, lw=1.6 if g == "cnn" else 1.2, marker="o", ms=2.5, label=lab)
        ax.axhline(0, color="0.5", lw=0.7)
        ax.set_xlabel(xl)
        ax.set_title(tt)
        ax.margins(0.04)
        ax.xaxis.set_major_formatter(KOMMA)
        ax.yaxis.set_major_formatter(KOMMA)
    axes[0].set_ylabel("Vorhersage − Beobachtung (sd)")
    names = {"cnn": "CNN", "cnn_korr": "CNN korr.", "cnn_nachbar": "CNN − Nachbarn",
             "pca_oos": "PCA-Referenz", "regionsmedian": "Regionsmedian"}
    cols = {"cnn": "#1b4f8a", "cnn_korr": "#7aa6d6", "cnn_nachbar": "#d4790c",
            "pca_oos": "#2a9d8f", "regionsmedian": "#8a8a8a"}
    sh = diag.set_index("geber").anteil_fehlalarme_2018_2020
    ax = axes[2]
    yy = np.arange(len(names))[::-1]
    ax.barh(yy, [sh[g] for g in names], color=[cols[g] for g in names], height=0.6)
    for y_, g in zip(yy, names):
        ax.text(sh[g] + 0.02, y_, f"{sh[g] * 100:.0f} %", va="center", fontsize=7)
    ax.axvline(0.3, color="0.5", lw=0.7, ls="--")
    ax.set_yticks(yy)
    ax.set_yticklabels(list(names.values()))
    ax.set_xlim(0, 1.15)
    ax.set_xticks([0, 0.5, 1])
    ax.set_xticklabels(["0", "50 %", "100 %"])
    ax.set_xlabel("Fehlalarme mit Bruch 2018–2020")
    ax.set_title("Fehlalarme in Dürrejahren")
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower left", ncol=3, bbox_to_anchor=(0.06, -0.01), handlelength=1.4)
    for a_, s in zip(axes, "abc"):
        letter(a_, s)
    fig.tight_layout(rect=(0, 0.08, 1, 1), w_pad=1.2)
    fig.savefig(path)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.environ.get("WK_OUT", "output"), help="Ausgabeordner von pruefstand.py")
    ap.add_argument("--npz", required=True)
    ap.add_argument("--predictions", required=True)
    ap.add_argument("--perf", required=True)
    ap.add_argument("--static", required=True)
    ap.add_argument("--candidates", required=True)
    a = ap.parse_args()
    res = pd.read_csv(os.path.join(a.results, "pruefstand_ergebnisse.csv"))
    diag = pd.read_csv(os.path.join(a.results, "pruefstand_bias_fehlalarme.csv"))
    erkennungskurven(res, os.path.join(a.results, "erkennungskurven.png"))
    saisontest(res, os.path.join(a.results, "saisontest.png"))
    tiefstand_bias((a.npz, a.predictions, a.perf, a.static, a.candidates), diag,
                   os.path.join(a.results, "tiefstand_bias.png"))


if __name__ == "__main__":
    main()

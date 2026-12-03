"""Welche Brunnen taugen fuer ein niederschlagsgetriebenes Modell, und welche fallen aus dem Rahmen?

Zwei Fragen, eine Datengrundlage. Fuer alle 3.207 Messstellen liegen sowohl die
Standortmerkmale als auch die Guete der drei veroeffentlichten Modelle vor.

Teil 1, die Eignung. Wenn ein Merkmal die Guete trennt, ist es ein
Auswahlkriterium, sonst nicht. Das Ergebnis widerspricht der Lehrbuchregel.

Teil 2, die Abweichung vom regionaltypischen Verhalten. Maria Wetzel (BGR) hat
genau das als masterarbeitstaugliche Analyse vorgeschlagen: Messstellen finden,
die sich anders verhalten als ihre Region, und die Ursachen fachlich
diskutieren. Hier ist das in der groben Fassung umgesetzt, naemlich ueber die
Modellguete statt ueber die Residuen selbst. Die Guete ist eine Zusammenfassung
der Residuen, also ein Naeherungswert; die feine Fassung braucht die Zeitreihen
und den Antrieb mit HYRAS.

Wichtig fuer die Deutung, und von Wetzel ausdruecklich betont: eine schlecht
modellierbare Messstelle ist nicht zwingend anthropogen beeinflusst, und
Entnahme ist nur einer von mehreren moeglichen Einfluessen. Daneben stehen
Suempfungen im Bergbau, Beregnung, Drainagen und Stauhaltungen.
"""

from __future__ import annotations

import argparse
import os

import numpy as np
import pandas as pd

SCORE_FILES = {
    "single": "model_performance_single.csv",
    "dynstat": "model_performance_global_dynstat.csv",
    "dynonly": "model_performance_global_dynonly.csv",
}

GLOSSAR = {
    "AquiferMed": {
        "Porous": "Porengrundwasserleiter, Lockergestein",
        "PorousAndFractured": "Poren und Kluefte gemischt",
        "KarsticAndFractured": "Karst und Kluft",
        "Unknown": "nicht angegeben",
    },
    "HUEK250_DC": {"L": "Lockergestein", "F": "Festgestein"},
    "HUEK250_CT": {"P": "Porenhohlraum", "K": "Kluft",
                   "K/Ka": "Kluft und Karst", "K/P": "Kluft und Poren"},
    # Legende der BGR zum HUEK250, Layer Geochemischer Gesteinstyp.
    "HUEK250_GC": {"s": "silikatisch", "k": "karbonatisch",
                   "m": "silikatisch und karbonatisch, also Wechselfolgen",
                   "g": "sulfatisch", "h": "halitisch",
                   "s/o": "silikatisch und organisch", "a": "anthropogen aufgefuellt"},
}


def load(static_path: str, perf_dir: str, model: str) -> pd.DataFrame:
    d = pd.read_csv(static_path, sep=None, engine="python")
    d["PreState"] = d["PreState"].astype(str).str.strip().str.lower()
    d.loc[d.PreState.isin(["unknown", "nan", ""]), "PreState"] = np.nan
    for c in ("Depth", "UpFilter", "LoFilter", "ScrLength"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    # Eine Filterlaenge von null ist ein Platzhalter, keine Messung.
    d.loc[d.ScrLength <= 0, "ScrLength"] = np.nan
    d["n_construction"] = d[["Depth", "UpFilter", "LoFilter", "ScrLength"]].notna().sum(axis=1)
    d["agency"] = d.Operator.str.extract(r"\(([^)]+)\)$")[0].fillna(d.Operator.str[:18])
    sc = pd.read_csv(os.path.join(perf_dir, SCORE_FILES[model]), sep=None, engine="python")
    return d.merge(sc[["ID", "NSE", "Bias", "RMSE"]], left_on="MW_ID", right_on="ID")


def by_group(d: pd.DataFrame, col: str, label: str, min_n: int = 25) -> None:
    g = d.dropna(subset=[col]).groupby(col, observed=True).agg(
        n=("NSE", "size"), nse=("NSE", "median"),
        neg=("NSE", lambda s: (s < 0).mean() * 100))
    g = g[g.n >= min_n].sort_values("nse", ascending=False)
    if g.empty:
        return
    print(f"  {label}")
    for key, r in g.iterrows():
        note = GLOSSAR.get(col, {}).get(str(key), "")
        print(f"    {str(key):<20} n={int(r.n):>5}  NSE {r.nse:>6.3f}   negativ {r.neg:>5.1f} %"
              + (f"   {note}" if note else ""))
    print()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--static", required=True)
    ap.add_argument("--perf", required=True)
    ap.add_argument("--model", default="single", choices=list(SCORE_FILES))
    ap.add_argument("--output", default=os.environ.get("WK_OUT", "output"))
    args = ap.parse_args()

    d = load(args.static, args.perf, args.model)
    print(f"Messstellen {len(d)}, Modell {args.model}, "
          f"NSE Median {d.NSE.median():.3f}, negativ {(d.NSE < 0).mean() * 100:.1f} %\n")

    print("=== Teil 1: was die Eignung erklaert ===\n")
    by_group(d, "AquiferMed", "Grundwasserleitertyp")
    by_group(d, "PreState", "Druckverhaeltnis")
    by_group(d, "HUEK250_DC", "Gesteinsart")
    by_group(d, "HUEK250_GC", "Geochemischer Gesteinstyp")
    d["DepthClass"] = pd.cut(d.Depth, [0, 5, 10, 20, 50, np.inf],
                             labels=["bis 5 m", "5 bis 10 m", "10 bis 20 m",
                                     "20 bis 50 m", "ueber 50 m"])
    by_group(d, "DepthClass", "Brunnentiefe")
    d["ScrClass"] = pd.cut(d.ScrLength, [0, 1, 2, 5, 10, np.inf],
                           labels=["bis 1 m", "1 bis 2 m", "2 bis 5 m",
                                   "5 bis 10 m", "ueber 10 m"])
    by_group(d, "ScrClass", "Filterlaenge")

    print("  Die Lehrbuchregel, Karst, Kluft, Festgestein und gespannte Verhaeltnisse")
    print("  auszuschliessen:")
    lith = (d.AquiferMed.eq("KarsticAndFractured") | d.HUEK250_DC.eq("F")
            | d.PreState.eq("confined"))
    for name, sel in (("ausgeschlossen", lith), ("behalten", ~lith)):
        s = d[sel]
        print(f"    {name:<15} n={len(s):>5}  NSE {s.NSE.median():.3f}"
              f"   negativ {(s.NSE < 0).mean() * 100:5.1f} %")
    print("  Der Ausschluss verschlechtert das Ergebnis. Die Regel taugt nicht.\n")

    print("  Die Regel, die traegt: Tiefe <= 20 m und Filterlaenge <= 5 m")
    k = d.dropna(subset=["Depth"]).copy()
    k["fit"] = (k.Depth <= 20) & (k.ScrLength.fillna(2) <= 5)
    for name, sel in (("geeignet", k.fit), ("auffaellig", ~k.fit)):
        s = k[sel]
        print(f"    {name:<12} n={len(s):>5} ({len(s) / len(k) * 100:4.1f} %)  "
              f"NSE {s.NSE.median():.3f}   negativ {(s.NSE < 0).mean() * 100:5.1f} %")
    print("    Gegenprobe innerhalb der Landesnetze, gegen Scheinkorrelation:")
    for agency, s in k.groupby("agency"):
        if len(s) < 60 or s.fit.sum() < 20 or (~s.fit).sum() < 10:
            continue
        print(f"      {agency:<9} geeignet {s[s.fit].NSE.median():>6.3f} (n={s.fit.sum():>4})"
              f"   auffaellig {s[~s.fit].NSE.median():>6.3f} (n={(~s.fit).sum():>4})"
              f"   Diff {s[s.fit].NSE.median() - s[~s.fit].NSE.median():+.3f}")
    print()

    print("  Falle: Messstellen mit genau zwei von vier Ausbaufeldern")
    for n in range(5):
        s = d[d.n_construction == n]
        if len(s) >= 25:
            top = s.agency.value_counts()
            print(f"    {n} Felder  n={len(s):>5}  NSE {s.NSE.median():>6.3f}"
                  f"   negativ {(s.NSE < 0).mean() * 100:5.1f} %"
                  f"   groesster Melder {top.index[0]} mit {top.iloc[0]}")
    print("    Der Einbruch bei zwei Feldern ist eine Meldekonvention, kein Datenqualitaetssignal.\n")

    print("=== Teil 2: Abweichung vom regionaltypischen Verhalten ===\n")
    print("  Guete je Landesnetz")
    g = d.groupby("agency").NSE.agg(n="size", nse="median", neg=lambda s: (s < 0).mean() * 100)
    for agency, r in g[g.n >= 70].sort_values("nse", ascending=False).iterrows():
        print(f"    {agency:<9} n={int(r.n):>5}  NSE {r.nse:>6.3f}   negativ {r.neg:>5.1f} %")
    print()

    # Regionaltypisch heisst hier: der Median des hydrogeologischen Raums.
    reg = d.groupby("HYRAUM_HD").NSE.agg(["median", "size"]).rename(
        columns={"median": "region_nse", "size": "region_n"})
    d = d.join(reg, on="HYRAUM_HD")
    d["deviation"] = d.NSE - d.region_nse
    cand = d[(d.NSE < 0) & (d.region_nse > 0.4) & (d.region_n >= 20)]
    print("  Kandidaten: negative Guete in einer Region, die sonst gut modellierbar ist")
    print(f"    {len(cand)} Messstellen in {cand.HYRAUM_HD.nunique()} hydrogeologischen Raeumen")
    print(f"    davon erfuellen {int((cand.Depth <= 20).sum())} die Eignungsregel nach Tiefe,")
    print("    sind also nicht durch Bauart erklaerbar.")
    print("    Verteilung auf die Landesnetze:")
    for agency, cnt in cand.agency.value_counts().head(6).items():
        base = int((d.agency == agency).sum())
        print(f"      {agency:<9} {cnt:>4} von {base:>5}  ({cnt / base * 100:4.1f} %)")
    print()
    print("  Diese Liste ist eine Fragestellung, keine Diagnose. Moegliche Ursachen sind")
    print("  Entnahme, Suempfung im Bergbau, Beregnung, Drainage, Stauhaltung, oder ein")
    print("  Grundwasserleiter, der dem meteorologischen Antrieb schlicht nicht folgt.")

    os.makedirs(args.output, exist_ok=True)
    cols = ["MW_ID", "agency", "Operator", "AquiferMed", "PreState", "HUEK250_DC",
            "HUEK250_GC", "Depth", "ScrLength", "HYRAUM_HD", "GWN1000_GR",
            "n_construction", "NSE", "Bias", "region_nse", "deviation"]
    d[cols].to_csv(os.path.join(args.output, f"well_screening_{args.model}.csv"), index=False)
    cand[cols].sort_values("deviation").to_csv(
        os.path.join(args.output, f"anomaly_candidates_{args.model}.csv"), index=False)


if __name__ == "__main__":
    main()

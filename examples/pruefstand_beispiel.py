"""Der Pruefstand in klein, mit kuenstlichen Daten. Laeuft in Sekunden, ohne Download.

Wozu: Wer die Idee verstehen oder ein eigenes Verfahren pruefen will, braucht
dafuer nicht 3.207 Messstellen. Dieses Beispiel baut ein kuenstliches Messnetz,
schleust bekannte Absenkungen ein und misst, wie oft drei Verfahren sie finden.
Es nutzt dieselben Funktionen wie analysis/pruefstand.py.

Aufruf (aus dem Repository-Ordner):
    pip install -e ".[analysis]"
    python examples/pruefstand_beispiel.py

Eigenes Verfahren einhaengen: eine Funktion schreiben, die fuer jede
Wirtsmessstelle ein Residuum im Testfenster liefert (Beobachtung minus
Erwartung, in Metern), und sie in GEBER eintragen. Siehe mein_verfahren unten.
"""

from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "analysis"))
import pruefstand as ps  # noqa: E402

rng = np.random.default_rng(42)

# 1. Ein kuenstliches Messnetz im GEMS-GER-Wochenraster: zwei Regionen mit je
#    40 Messstellen. Jede Region hat zwei gemeinsame Muster (Klima), jede
#    Messstelle ein eigenes Rauschen. Das ersetzt die echten Ganglinien.
dates = pd.date_range("1991-01-07", "2022-12-26", freq="7D")
te = np.asarray(dates >= ps.TEST_FROM)          # Testfenster 2013-2022
hist = np.asarray(dates.year <= ps.HIST_TO_YEAR)  # Referenzzeitraum 1991-2012
dte = dates[te]


def ar1(n_rows, n, phi, sd):
    e = rng.normal(0, sd * np.sqrt(1 - phi**2), (n_rows, n))
    out = np.zeros_like(e)
    for t in range(n):
        out[:, t] = (out[:, t - 1] * phi if t else 0) + e[:, t]
    return out


season = np.sin(2 * np.pi * (dates.day_of_year.to_numpy() - 80) / 365.25)
blocks, labels = [], []
for reg in (1, 2):
    climate = ar1(2, len(dates), 0.97, 1.0)
    climate[0] += 0.8 * season                    # gemeinsamer Jahresgang
    loadings = rng.normal(1, 0.4, (40, 2))
    blocks.append(50 + loadings @ climate + ar1(40, len(dates), 0.9, 0.25))
    labels += [reg] * 40
G = np.vstack(blocks)
meta = pd.DataFrame({"hyraum": labels})

# 2. Residuengeber. Ein "Modell" gibt es hier nicht; stattdessen die zwei
#    modellfreien Verfahren aus dem Pruefstand: PCA-Referenz (Lehr & Lischeid,
#    angepasst nur auf 1991-2012) und Regionsmedian.
gen = {}
for reg in (1, 2):
    members = np.flatnonzero(meta.hyraum == reg)
    Gm = G[members]
    Z = (Gm - Gm[:, hist].mean(1, keepdims=True)) / Gm[:, hist].std(1, keepdims=True)
    comp, _ = ps.stable_components(Z[:, hist], rng, n_sub=30)
    print(f"Region {reg}: {len(comp)} stabile Komponenten")
    gen.update(ps.region_generators(G, te, hist, members, comp))

hosts = np.arange(len(G))                         # hier ist jede Messstelle Wirt


def mein_verfahren(G, hosts):
    """Beispiel fuer ein eigenes Verfahren: Abweichung vom eigenen Mittel 1991-2012.

    Bewusst schlicht. Es kennt weder Klima noch Nachbarn und sollte schlechter
    abschneiden als die beiden anderen.
    """
    return G[hosts][:, te] - G[hosts][:, hist].mean(1, keepdims=True)


GEBER = {
    "PCA-Referenz": np.array([gen[w]["e_b"] for w in hosts]),
    "Regionsmedian": np.array([gen[w]["e_d"] for w in hosts]),
    "eigenes Mittel": mein_verfahren(G, hosts),
}

# 3. Bekannte Absenkungen einschleusen: Sprung, Trend, Sommerabsenkung und
#    fruehe Entnahme, Staerke als Varianzverhaeltnis Signal zu Ganglinie.
cases = ps.make_signals(G, te, dates, hosts, rng)
var_hist = G[hosts][:, hist].var(1)

# 4. Bewerten: Schwelle = 95. Perzentil der unveraenderten Reihen (5 % Fehlalarm),
#    Trefferquote = Anteil der Reihen mit Signal ueber dieser Schwelle.
SCORES = {
    "Abweichungsmass": lambda E: ps.score_abw(E, var_hist),
    "Bruchtest": lambda E: ps.score_cusum(E, "segment")[0],
    "Saisontest": lambda E: ps.score_saison(E, dte)[0],
}
rows = []
for g, E0 in GEBER.items():
    for sname, f in SCORES.items():
        y = f(E0)
        for (kind, r), (S, _on, _a) in cases.items():
            if r not in (0.1, 0.3, 1.0):
                continue
            rows.append({"Verfahren": g, "Score": sname, "Signal": kind, "Staerke": r,
                         "Trefferquote": ps.metrics(f(E0 + S), y)["tpr"]})
tab = pd.DataFrame(rows).pivot_table(index=["Signal", "Staerke"],
                                     columns=["Score", "Verfahren"],
                                     values="Trefferquote").round(2)
pd.set_option("display.width", 200)
print("\nTrefferquote bei 5 % Fehlalarm (80 Messstellen, also grob):\n")
print(tab.to_string())
print("""
Lesehilfe: 0,05 ist Zufall. Der Bruchtest soll Sprung und Trend finden, der Saisontest
Sommer und fruehe Entnahme. Das eigene Mittel kennt das Klima nicht und bleibt beim
Abweichungsmass und beim Bruchtest zurueck. Beim Saisontest haelt es mit, weil der Test
nur Jahre derselben Messstelle vergleicht und die Jahresform in diesem kuenstlichen Netz
kaum von Jahr zu Jahr schwankt. Ob das auch auf echten Ganglinien traegt, ist offen.

Das kuenstliche Netz ist viel gutmuetiger als echte Ganglinien. Die Zahlen fuer
GEMS-GER stehen in docs/PRUEFSTAND.md.""")

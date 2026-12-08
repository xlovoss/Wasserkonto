"""Baut aus GEMS-GER dynamic/MW_*.csv eine kompakte Wochenmatrix fuer pruefstand.py.

Eine CSV je Messstelle (1.669 Wochen, 18 Spalten, zusammen knapp 1 GB) wird zu
einer einzigen .npz-Datei von etwa 27 MB mit den Feldern

    ids    Messstellen-IDs, numerisch sortiert (MW_1, MW_2, ...)
    dates  Montage 1991-01-07 bis 2022-12-26
    GWL, GWL_flag, HYRAS_pr, DWD_evapo_p   Matrix Messstellen x Wochen

Andere Messnetze: Jede Quelle, die sich auf ein gemeinsames Wochenraster
bringen laesst, kann so aufbereitet werden. pruefstand.py braucht nur ids,
dates und GWL; die Spaltennamen sind unten in COLUMNS festgelegt.

Aufruf:
    python analysis/build_weekly_matrix.py --dynamic GEMS-GER_data/dynamic \
        --output gems_ger_v5_wochen.npz
"""

from __future__ import annotations

import argparse
import glob
import os

import numpy as np
import pandas as pd

COLUMNS = ("GWL", "GWL_flag", "HYRAS_pr", "DWD_evapo_p")


def build(dynamic_dir: str, output: str, columns=COLUMNS, verbose: bool = True) -> None:
    files = glob.glob(os.path.join(dynamic_dir, "MW_*.csv"))
    ids = sorted((os.path.basename(f)[:-4] for f in files), key=lambda s: int(s[3:]))
    if not ids:
        raise SystemExit(f"keine MW_*.csv in {dynamic_dir}")
    mats = {c: [] for c in columns}
    index = None
    for i, w in enumerate(ids):
        # Die erste, unbenannte Spalte ist das Datum.
        d = pd.read_csv(os.path.join(dynamic_dir, f"{w}.csv"), index_col=0,
                        usecols=lambda c: c.startswith("Unnamed") or c in columns)
        if index is None:
            index = d.index.to_numpy()
        elif not (d.index.to_numpy() == index).all():
            raise SystemExit(f"{w}: anderes Datumsraster als {ids[0]}")
        for c in columns:
            mats[c].append(d[c].astype(float).to_numpy())
        if verbose and i % 500 == 0:
            print(f"{i} / {len(ids)}", flush=True)
    arrays = {c: np.array(mats[c], dtype=np.float64 if c == "GWL" else np.float32) for c in columns}
    np.savez_compressed(output, ids=np.array(ids), dates=index.astype(str), **arrays)
    if verbose:
        print(f"fertig: {len(ids)} Messstellen, {len(index)} Wochen -> {output}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dynamic", required=True, help="Ordner mit den MW_*.csv aus GEMS-GER")
    ap.add_argument("--output", default="gems_ger_v5_wochen.npz")
    a = ap.parse_args()
    build(a.dynamic, a.output)


if __name__ == "__main__":
    main()

# Leitfaden: Menschliche Einflüsse in Grundwasserganglinien finden

Für Landesämter, Wasserversorger, Studierende und alle, die das selbst
umsetzen wollen, auf GEMS-GER oder auf einem eigenen Messnetz. Der Leitfaden
erklärt die Idee, den Ablauf und die Fallen. Die Belege mit allen Zahlen
stehen in [`PRUEFSTAND.md`](PRUEFSTAND.md).

## In fünf Minuten

```bash
git clone https://github.com/xlovoss/Wasserkonto.git && cd Wasserkonto
pip install -e ".[analysis,dev]"
python examples/pruefstand_beispiel.py     # künstliches Messnetz, wenige Sekunden
pytest tests/test_pruefstand.py            # was die Verfahren können und was nicht
```

Das Beispiel baut ein kleines künstliches Messnetz, schleust bekannte
Absenkungen ein und zeigt, wie oft welche Methode sie findet. Danach ist der
ganze Ablauf einmal durchlaufen.

## 1. Die Frage richtig stellen

Drei Fragen werden oft verwechselt:

| Frage | Beispiel | Ohne Entnahmedaten möglich? |
|---|---|---|
| **Erkennen** | Verhält sich diese Messstelle anders als erwartet? | ja, für ganze Messnetze |
| **Datieren** | Seit wann? | ja, wenn der Einfluss im betrachteten Zeitraum beginnt |
| **Zuordnen** | Warum? Wer entnimmt? | nur im Einzelfall, mit Wissen vor Ort |

Alles in diesem Leitfaden betrifft Erkennen und Datieren. Eine Messstelle auf
einer Kandidatenliste ist ein Anlass nachzufragen, kein Nachweis.

## 2. Was man braucht

- **Grundwasserstände auf einem gemeinsamen Wochenraster**, möglichst lang.
  GEMS-GER liefert 3.207 Messstellen 1991–2022. Ein eigenes Messnetz geht
  genauso, siehe `analysis/build_weekly_matrix.py`.
- **Einen Referenzzeitraum** (hier 1991–2012), in dem die Erwartung gelernt
  wird, und ein **Prüffenster** danach (hier 2013–2022).
- **Mindestens 20 Messstellen je Raum**, für die regionalen Verfahren. Wir
  nutzen die Hydrogeologischen Räume (`HYRAUM_HD` in GEMS-GER).
- **Optional eine klimagetriebene Vorhersage** je Messstelle für das
  Prüffenster, etwa das Einzelmessstellen-CNN aus dem GEMS-GER-Supplement oder
  ein eigenes Modell. Ohne Modell funktionieren die regionalen Verfahren
  trotzdem.

## 3. Der Ablauf

### Schritt 1: Daten aufbereiten

```bash
python analysis/build_weekly_matrix.py --dynamic GEMS-GER_data/dynamic --output gems_ger_v5_wochen.npz
```

Aus knapp 1 GB CSV wird eine Datei von etwa 27 MB. Eigene Daten: auf dasselbe
Format bringen (Felder `ids`, `dates`, `GWL`).

### Schritt 2: Eine Erwartung bilden (Residuengeber)

Jedes Verfahren sagt, wie die Ganglinie *ohne* Einfluss aussehen sollte. Das
Residuum ist Beobachtung minus Erwartung.

| Verfahren | Idee | Braucht | Stärke | Schwäche |
|---|---|---|---|---|
| **Klimamodell** (CNN) | Was erklärt das Wetter? | Vorhersage | am empfindlichsten | überschätzt tiefe Stände, Dürrejahre erzeugen Fehlalarme |
| **Modell minus Nachbarn** | Wie weicht der Modellfehler vom Fehler der Nachbarn ab? | Vorhersage, Raum | Dürrefehler heben sich auf | etwas weniger empfindlich |
| **PCA-Referenz** (Lehr & Lischeid 2020) | Was erklären die gemeinsamen Muster der Nachbarn? | nur Ganglinien | kein Modell nötig | ein Einfluss, den viele teilen, verschwindet |
| **Regionsmedian** | Wie weicht die Messstelle vom typischen Nachbarn ab? | nur Ganglinien | einfach | grob |

**Wichtig:** Die PCA-Referenz nur auf dem Referenzzeitraum anpassen. Über die
ganze Reihe angepasst nimmt sie ein Drittel des Signals mit auf.

### Schritt 3: Das Residuum bewerten (Scores)

Welcher Score passt, hängt von der Form des Einflusses ab:

| Form | Beispiel | Score | Liefert ein Datum? |
|---|---|---|---|
| beliebig | | **Abweichungsmaß**: mittleres Quadrat des Residuums | nein |
| Sprung, Trend | neue Fassung, Brunnen in Betrieb | **Bruchtest** (CUSUM, Streuung nach Segmentabzug) | Woche |
| Sommerabsenkung | Beregnung, saisonale Förderung | **Saisontest**: Sommer minus Winter je hydrologischem Jahr, vorher gegen nachher | Jahr |

Wie gut das im echten Netz trägt (GEMS-GER, 5 % Fehlalarm, Stärke als
Varianzverhältnis Signal zu Ganglinie):

| Form | bester Score | gefunden bei r = 0,1 | bei r = 0,3 |
|---|---|---|---|
| Sprung | Abweichungsmaß mit CNN | 31 % | 69 % |
| Trend | Abweichungsmaß mit CNN | 26 % | 61 % |
| Sommerabsenkung | Saisontest mit CNN minus Nachbarn | 60 % | 89 % |

r = 0,1 entspricht im Median rund 23 cm Sprung oder 36 cm Spitzenabsenkung im
Sommer, r = 0,3 rund 40 cm bzw. 61 cm. Darunter ist ein Einfluss kaum von
natürlicher Schwankung zu trennen.

### Schritt 4: Schwellen aus dem eigenen Netz

Keine festen Grenzwerte. Die Schwelle ist das 95. Perzentil der Scores
unauffälliger Messstellen (Wirte). So schlagen von diesen 5 % an, und das ist
die Fehlalarmrate, mit der man rechnet.

### Schritt 5: Den eigenen Prüfstand rechnen

Bevor man einer Kandidatenliste glaubt: künstliche Absenkungen bekannter Größe
in unauffällige Reihen einbauen und zählen, wie viele gefunden werden. Erst
dann weiß man, wie groß ein Einfluss sein muss, um in *diesem* Netz sichtbar zu
sein.

Die Liste bisher auffälliger Messstellen, die nicht als Wirt dienen sollen,
kommt aus der Ausbau- und Regionsprüfung:

```bash
python analysis/well_screening.py --static static_features_MW_1toMW_3207.csv \
  --perf model_performance/ --model single --output output
```

Dann der Prüfstand selbst:

```bash
python analysis/pruefstand.py --npz gems_ger_v5_wochen.npz \
  --predictions median_predictions.csv.gz --perf model_performance_single.csv \
  --static static_features_MW_1toMW_3207.csv \
  --candidates anomaly_candidates_single.csv --output output
python analysis/pruefstand_abbildungen.py --results output --npz gems_ger_v5_wochen.npz \
  --predictions median_predictions.csv.gz --perf model_performance_single.csv \
  --static static_features_MW_1toMW_3207.csv --candidates anomaly_candidates_single.csv
```

Laufzeit auf einem Laptop etwa sechs Minuten.

### Schritt 6: Von der Liste zur Fallstudie

1. Kandidaten nach Behörde und Raum ansehen. Häufen sie sich bei einer
   Behörde, kann es auch an Messtechnik oder Ausbau liegen.
2. Das geschätzte Datum prüfen: liegt es 2017–2018 oder 2003, ist eher eine
   Dürre im Spiel als ein Eingriff.
3. Ausbaudaten prüfen (Tiefe, Filterlänge, Druckverhältnisse), siehe
   `analysis/well_screening.py`.
4. Beim Betreiber oder Wasserversorger nachfragen, ob es zu diesem Zeitpunkt
   einen Eingriff gab. Erst das ist eine Zuordnung.

## 4. Fallen, in die wir gelaufen sind

- **Die Streuung unter dem Signal schätzen.** Unser erster Bruchtest schätzte
  die Streuung aus dem Residuum mit Signal. Je stärker das Signal, desto
  schwächer der Test. Die Streuung gehört nach Abzug des vermuteten Bruchs
  geschätzt.
- **Eine Referenz auf den Prüfzeitraum anpassen.** Dann lernt sie den
  Einfluss mit (PCA über die ganze Reihe: 30 % des Signals weg).
- **Dürrejahre für Eingriffe halten.** 90 % der Fehlalarme des Klimamodells
  datieren in 2018–2020. Eine Korrektur über den vorhergesagten Stand hilft
  nicht, eine über die Nachbarn schon.
- **Dauerhafte Einflüsse mit Bruchtests suchen.** Was schon vor dem
  Prüffenster bestand, hat darin keinen Beginn. Berlin fällt deshalb fast ganz
  aus der Konsensliste.
- **Den Score auf das eigene Testsignal zuschneiden.** Der Saisontest nutzt
  die hydrologischen Halbjahre, nicht die Wochen des eingebauten Signals, und
  wird zusätzlich an einer früheren Entnahme geprüft.
- **Einer Kandidatenliste ohne Vergleich glauben.** Im echten Netz markiert der
  Saisontest unter den unauffälligen Messstellen 3,5 %, unter allen übrigen
  4,2 %. Die Liste ist also fast nur Fehlalarm. Aussagekräftig sind erst
  örtliche Häufungen, die deutlich über der Fehlalarmrate liegen und eine
  Korrektur für viele getestete Gruppen überstehen (bei uns um Gifhorn und
  Nordhorn/Lingen sowie im Werratal).
- **Mehrheitsregeln überschätzen.** Die Verfahren markieren oft dieselben
  Messstellen. „Zwei von drei“ senkt die Fehlalarmrate dann kaum.
- **Regeln nach dem Ergebnis wählen.** Das Protokoll wird vor dem Rechnen
  festgelegt; jede spätere Änderung steht offen im Abschnitt „Abweichungen“.

## 5. Ein eigenes Verfahren prüfen

Ein Residuengeber ist eine Funktion, die für jede Wirtsmessstelle ein
Residuum im Prüffenster liefert (Matrix Messstellen × Wochen, in Metern). Ein
Score ist eine Funktion, die aus dieser Matrix einen Wert je Messstelle macht.
Beides lässt sich im Beispiel (`examples/pruefstand_beispiel.py`, Funktion
`mein_verfahren` und das Wörterbuch `SCORES`) einhängen und dann in
`analysis/pruefstand.py` übernehmen, in `base` und in der Schleife über die
Scores.

Ein neues Verfahren bekommt einen Test in `tests/test_pruefstand.py`, der
festhält, was es können soll, an künstlichen Daten mit bekanntem Ergebnis.

## 6. Was das Repository dafür enthält

| Datei | Zweck |
|---|---|
| `analysis/build_weekly_matrix.py` | GEMS-GER-CSV zu einer Wochenmatrix |
| `analysis/pruefstand.py` | Residuengeber, Scores, Prüfstand, Kandidatenlisten |
| `analysis/pruefstand_abbildungen.py` | die beiden Abbildungen |
| `analysis/well_screening.py` | Ausbau- und Regionsprüfung der Messstellen |
| `examples/pruefstand_beispiel.py` | der Ablauf in klein, mit künstlichen Daten |
| `tests/test_pruefstand.py` | was die Verfahren können, an künstlichen Daten |
| `docs/PRUEFSTAND.md` | Protokoll, Abweichungen, alle Ergebnisse |
| `docs/FINDINGS.md` | alle Befunde des Projekts, auch zurückgezogene |

## 7. Grenzen

- Die eingebauten Signale sind idealisiert, eine Form je Typ, nur Absenkungen.
- Das Klimamodell hat die Signale nie im Training gesehen. In Wirklichkeit
  steckt ein Einfluss oft schon in den Trainingsjahren, und dann ist er
  schwerer zu finden.
- Die Wirte sind unauffällig, nicht nachweislich unbeeinflusst.

## Quellen

- Lehr, C. & Lischeid, G. (2020): Efficient screening of groundwater head
  monitoring data for anthropogenic effects and measurement errors. HESS 24,
  501–513. https://doi.org/10.5194/hess-24-501-2020
- Shapoori, V. et al. (2015): Decomposing groundwater head variations into
  meteorological and pumping components: a synthetic study. Hydrogeology
  Journal 23, 1431–1448. https://doi.org/10.1007/s10040-015-1269-7
- Ohmer, M. et al. (2026): GEMS-GER. ESSD 18, 77–95.
  https://doi.org/10.5194/essd-18-77-2026
- Obergfell, C., Bakker, M. & Maas, K. (2019): Identification and explanation
  of a change in the groundwater regime using time series analysis.
  Groundwater 57(6), 886–894. https://doi.org/10.1111/gwat.12891

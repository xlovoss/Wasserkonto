# Prüfstand: eingeschleuste Absenkungen in GEMS-GER finden

Stand 07.12.2026. Dieses Protokoll wurde festgelegt, **bevor** gerechnet wurde.
Ergebnisse stehen weiter unten und ändern die Regeln nicht nachträglich.
Wo eine Regel nach dem ersten Lauf geändert werden musste, steht das unter
„Abweichungen vom Protokoll“.

## Frage

Wie zuverlässig finden verschiedene Verfahren einen menschlichen Einfluss in
einer Grundwasserganglinie, wenn man weiß, dass er da ist? Gemessen wird das,
indem künstliche Absenkungen bekannter Form und Stärke in reale, unauffällige
GEMS-GER-Reihen eingebaut werden. Vorbild ist die synthetische Prüfung von
Shapoori et al. (2015), hier aber für das Erkennen statt für das Zerlegen und
auf echten statt auf simulierten Ganglinien.

## Daten

- GEMS-GER v5, Spalte `GWL`, wöchentlich 1991-01-07 bis 2022-12-26
  (1.669 Wochen, 3.207 Messstellen), imputierte Werte eingeschlossen wie im
  offiziellen Benchmark.
- Referenzzeitraum 1991–2012, Testfenster 2013-01-07 bis 2022-12-26 (521 Wochen).
- `median_predictions.csv.gz`, Spalte `single_median`: Einzelmessstellen-CNN
  aus GEMS-GER (Median aus 20 Läufen), nur Testfenster.
- Statische Merkmale (`HYRAUM_HD`, Behörde) und die bisherige
  Kandidatenliste `anomaly_candidates_single.csv` aus `well_screening.py`.

## Wirtsmessstellen

Eine Messstelle ist Wirt, wenn alle drei gelten:

1. Test-NSE des CNN nach offizieller Formel mindestens 0,5,
2. sie steht nicht auf der bisherigen Kandidatenliste,
3. ihr Hydrogeologischer Raum (`HYRAUM_HD`) hat in GEMS-GER mindestens 20
   Messstellen (nötig für die regionalen Verfahren).

Jeder Wirt geht zweimal ein: unverändert als Kontrolle und mit Signal.

## Signale

Nur Absenkungen. Der Beginn τ wird je Wirt, Signaltyp und Stärke zufällig
gleichverteilt aus den Wochen 2015-01-05 bis 2020-12-28 gezogen.

- **Sprung:** ab τ konstant um a tiefer.
- **Trend:** ab τ linear fallend, am 2022-12-26 um a tiefer.
- **Sommerabsenkung:** ab τ in jedem Jahr eine Entnahme in den Kalenderwochen
  22 bis 39 (Juni bis September), durch einen exponentiellen Speicher mit
  6 Wochen Zeitkonstante verzögert und auf Spitze 1 normiert, dann mit a
  skaliert. Zeitkonstante: eigene Wahl.

**Stärke** als Varianzverhältnis r = Var(Signal) / Var(Ganglinie), beide über
die 521 Testwochen der unveränderten Reihe, mit r ∈ {0,01; 0,03; 0,1; 0,3; 1}.
Daraus folgt a je Fall. a wird zusätzlich in Metern berichtet.

## Residuengeber

Jedes Verfahren liefert für das Testfenster ein Residuum e(t) = Beobachtung
minus Erwartung, in Metern.

- **(a) CNN:** e = GWL − `single_median`.
- **(b) PCA außerhalb der Stichprobe:** je Raum werden alle Reihen mit
  Mittelwert und Standardabweichung 1991–2012 standardisiert. Für die
  Zielmessstelle wird eine PCA über die übrigen Messstellen des Raums im
  Zeitraum 1991–2012 gerechnet, ihre Komponentenwerte werden auf 1991–2022
  fortgeschrieben, die Zielreihe wird darauf auf 1991–2012 regressiert und
  ins Testfenster übertragen. Die Zahl k der Komponenten folgt Lehr & Lischeid
  (2020): Kandidaten mit Eigenwert über 1, stabil ist eine Komponente, wenn ihr
  Zeitmuster in Teilstichproben (70 % der Messstellen bzw. 70 % der Wochen) im
  Median mit R² über 0,9 wiederkehrt. Statt 10.000 werden 100 Teilstichproben
  je Richtung gezogen (Rechenzeit). k wird je Raum einmal mit allen
  Messstellen bestimmt.
- **(c) PCA wie im Original:** wie (b), aber die Regression wird über die ganze
  Reihe 1991–2022 angepasst. Ein Signal im Testfenster wird dann teilweise von
  den Koeffizienten aufgenommen.
- **(d) Regionsmedian:** e = (z_i − Median der z-Werte der übrigen Messstellen
  des Raums) · s_i, mit z und s aus 1991–2012.

Weil die Signale nur im Testfenster liegen und weder das CNN noch die PCA der
übrigen Messstellen sie sehen, gilt für (a), (b) und (d) e_mit = e_ohne + s,
für (c) e_mit = e_ohne + (I − H)s mit der Hutmatrix H der Regression über
1991–2022. Das wird an 20 Wirten gegen eine explizite Neuanpassung geprüft.

## Scores

Auf e(t) über die 521 Testwochen:

- **Abweichungsmaß:** mittleres Quadrat von e, geteilt durch die Varianz der
  Ganglinie 1991–2012.
- **CUSUM-Bruchstatistik:** C_k = Summe der zentrierten Residuen bis Woche k,
  Statistik max |C_k| / (σ_LR · √n). σ_LR ist die Langzeit-Standardabweichung
  unter AR(1), σ_LR² = σ²(1 + φ)/(1 − φ), φ aus e im Testfenster. Die Woche
  des Maximums ist der geschätzte Beginn τ̂.

## Maße

Je Residuengeber × Score × Signaltyp × Stärke:

- **AUC:** Wahrscheinlichkeit, dass eine Reihe mit Signal einen höheren Score
  hat als eine Kontrolle (Mann-Whitney über alle Wirte).
- **Trefferquote bei 5 % Fehlalarm:** Schwelle = 95. Perzentil der
  Kontroll-Scores desselben Gebers und Scores.
- **Beginnfehler:** Median von |τ̂ − τ| in Wochen über die Treffer, nur CUSUM.
- 95-%-Intervalle per Bootstrap über Wirte (1.000 Ziehungen).

## Tiefstand-Bias

Für das CNN wird das Residuum in Einheiten der Standardabweichung 1991–2012 als
Funktion von u = (Vorhersage − Mittel 1991–2012) / Standardabweichung 1991–2012
gelernt: Median je Klasse von 20 Quantilklassen von u, über die Kontrollen
gepoolt. Nur die Vorhersage geht ein, nicht die Beobachtung, damit ein Signal
nicht wegkorrigiert wird. Kreuzvalidierung: Wirte in 5 Gruppen, jede Gruppe
wird mit der Korrektur aus den anderen vier korrigiert. Verglichen werden Bias
im untersten Dezil, Trefferquoten bei gleicher Fehlalarmrate und der Anteil
der Kontroll-Fehlalarme mit geschätztem Beginn in 2018–2020.

## Echte Kandidaten

Alle 3.207 Messstellen werden mit denselben Gebern und Schwellen bewertet
(CNN mit Bias-Korrektur). Weil (b) und (c) dieselben Komponenten nutzen,
zählen sie als eine Familie. Kandidat ist, wer in mindestens zwei von drei
Familien (CNN, PCA, Regionsmedian) mit einem der beiden Scores über der
Schwelle liegt **und** in mindestens einer Familie einen CUSUM-Treffer mit
datierbarem Beginn hat. Messstellen in Räumen unter 20 Messstellen haben nur
das CNN und können kein Kandidat werden.

## Zufall

Saat 20261207 für Beginnwochen, Teilstichproben, Bootstrap und Kreuzvalidierung.

## Bekannte Grenzen vorab

- Wirte sind unauffällig, nicht nachweislich unbeeinflusst. Ein schon
  vorhandener Einfluss macht Kontrollen auffälliger und senkt die AUC.
- Das CNN hat das Signal nie im Training gesehen. Das ist günstiger als in
  Wirklichkeit, wo ein Einfluss oft schon in den Trainingsjahren steckt.
- Die Signale sind idealisiert: eine Form je Typ, nur Absenkungen.

## Abweichungen vom Protokoll

Alle nach dem ersten Lauf, alle hier offengelegt.

1. **PCA einmal je Raum statt je Zielmessstelle.** Eine eigene PCA je
   Messstelle dauerte in Räumen mit mehreren hundert Messstellen zu lange.
   Jetzt werden die Ladungen einmal je Raum aus 1991–2012 bestimmt und der
   Beitrag der Zielmessstelle aus den Komponentenwerten herausgerechnet. Ihre
   Reihe, und damit ein Signal im Testfenster, geht so nie in die eigene
   Referenz ein. Ihre Werte 1991–2012 beeinflussen die Ladungen geringfügig mit.
2. **Teilstichproben für die Stabilität randomisiert zerlegt** (führende
   Komponenten nach Halko et al.), aus Rechenzeitgründen.
3. **CUSUM nach Protokoll ist untauglich.** φ und σ wurden aus dem Residuum mit
   Signal geschätzt. Ein Sprung macht das Residuum stark autokorreliert, die
   Langzeitstreuung wächst, und die Statistik sinkt, je stärker das Signal ist:
   bei der Sommerabsenkung mit r = 1 fällt die AUC auf 0,24 bis 0,38, also
   unter Zufall. Ergänzt wurde eine Fassung, die φ und σ nach Abzug der beiden
   Segmentmittel um den geschätzten Bruch schätzt (`cusum_segment`). Beide
   stehen in der Ergebnistabelle, die Kandidatenliste nutzt die neue Fassung.
4. **Nachbarkorrektur nachträglich ergänzt** (`cnn_nachbar`): CNN-Residuum
   minus Median der CNN-Residuen der übrigen Messstellen im Raum. Anlass war,
   dass die Korrektur über die Vorhersage den Tiefstand-Bias kaum senkte.
5. **Zufallsströme getrennt:** Saat 20261207 für die Stabilitätsprüfung,
   +1 für die Signale, +2 für den Bootstrap, +3 für die Kreuzvalidierung.

## Ergebnisse

### Wirte und Referenzen

1.611 der 3.207 Messstellen sind Wirte, in 24 Hydrogeologischen Räumen. Die
selbst berechnete CNN-NSE stimmt mit der KIT-Scoredatei auf 1,4e-11 überein.
Je Raum sind 1 bis 11 Komponenten stabil, zusammen 43 % bis 89 % der Varianz
(`pruefstand_pca_regionen.csv`).

Ohne Signal ist das Abweichungsmaß der Wirte im Median 0,369 (CNN), 0,275
(CNN minus Nachbarn), 0,237 (PCA außerhalb der Stichprobe), 0,162 (PCA wie
Lehr & Lischeid) und 0,430 (Regionsmedian), jeweils als mittleres Quadrat des
Residuums durch die Varianz 1991–2012.

### Signalgrößen

Median der Signalhöhe a in Metern:

| r | 0,01 | 0,03 | 0,1 | 0,3 | 1 |
|---|---|---|---|---|---|
| Sprung | 0,07 | 0,13 | 0,23 | 0,40 | 0,73 |
| Trend (Endwert) | 0,11 | 0,19 | 0,35 | 0,60 | 1,09 |
| Sommerabsenkung (Spitze) | 0,11 | 0,19 | 0,36 | 0,61 | 1,13 |

### Trefferquote bei 5 % Fehlalarm, Abweichungsmaß

| Signal, r | CNN | CNN − Nachbarn | PCA außerhalb | PCA wie Lehr | Regionsmedian |
|---|---|---|---|---|---|
| Sprung 0,1 | 0,31 | 0,27 | 0,24 | 0,14 | 0,19 |
| Sprung 0,3 | 0,69 | 0,63 | 0,58 | 0,35 | 0,46 |
| Sprung 1 | 0,98 | 0,96 | 0,95 | 0,88 | 0,89 |
| Trend 0,1 | 0,26 | 0,20 | 0,19 | 0,11 | 0,14 |
| Trend 0,3 | 0,61 | 0,52 | 0,45 | 0,30 | 0,32 |
| Sommer 0,1 | 0,20 | 0,17 | 0,15 | 0,10 | 0,13 |
| Sommer 0,3 | 0,48 | 0,44 | 0,37 | 0,29 | 0,32 |
| Sommer 1 | 0,95 | 0,95 | 0,91 | 0,92 | 0,82 |

Alle Stufen, AUC und 95-%-Intervalle stehen in `pruefstand_ergebnisse.csv`,
die Kurven in `erkennungskurven.png`.

**Unter r = 0,1 findet kein Verfahren mehr als ein Drittel der Signale.**
Verlässlich, also in mehr als der Hälfte der Fälle, wird ein Sprung erst ab
r = 0,3 erkannt, das sind im Median rund 40 cm. Shapoori et al. nennen 0,1 als
untere Grenze für eine brauchbare Zerlegung; für das Erkennen auf echten
Ganglinien ist das eher die Grenze, ab der überhaupt etwas zu sehen ist.

**Die PCA wie im Original verliert ein Drittel des Signals.** Weil die
Regression über die ganze Reihe angepasst wird, nehmen die Koeffizienten im
Median 30 % der Signalvarianz auf, und sie ist in jeder Zeile der Tabelle das
schwächste Verfahren. Für das Erkennen gehört die Anpassung auf den
Referenzzeitraum beschränkt.

**Das CNN ist hier am empfindlichsten**, aber unter der günstigsten Annahme:
es hat das Signal nie im Training gesehen. Die PCA-Referenz außerhalb der
Stichprobe hat das kleinere Grundresiduum und erkennt trotzdem weniger.

### Bruchtest

Mit der korrigierten CUSUM-Fassung wird ein Sprung ab r = 0,3 in 40 % bis 50 %
der Fälle erkannt, bei r = 1 in 66 % bis 83 %, und der Beginn sitzt dann auf
1 bis 2 Wochen genau. Ein Trend wird schlecht datiert: der geschätzte Bruch
liegt im Median 67 bis 90 Wochen neben dem wahren Beginn. **Die
Sommerabsenkung findet kein Bruchtest** (Trefferquote nie über 6 %); sie ist
eine Änderung der Jahresform, kein Niveausprung, und braucht einen eigenen
Score.

### Tiefstand-Bias

| Geber | Bias tiefstes Dezil | Bias alle Wochen | Fehlalarme mit Bruch 2018–2020 |
|---|---|---|---|
| CNN | +0,198 m | +0,034 m | 90 % |
| CNN, über Vorhersage korrigiert | +0,142 m | −0,009 m | 90 % |
| CNN minus Nachbarn | +0,079 m | +0,007 m | 68 % |
| PCA außerhalb der Stichprobe | +0,087 m | +0,005 m | 56 % |
| PCA wie Lehr & Lischeid | +0,071 m | +0,001 m | 56 % |
| Regionsmedian | +0,210 m | +0,014 m | 51 % |

Bias als Vorhersage minus Beobachtung, Median über die Wirte. Fehlalarme:
unveränderte Wirte mit CUSUM über der 5-%-Schwelle (81 je Geber); bei
gleichmäßiger Verteilung über zehn Jahre lägen 30 % in 2018–2020.

**Die Korrektur über die Vorhersage hilft fast nicht.** Sie nimmt den
mittleren Versatz weg, aber der Fehler hängt davon ab, wie tief die
*Beobachtung* fällt, nicht wie tief die Vorhersage liegt (`tiefstand_bias.png`,
Felder a und b). Eine Korrektur über die Beobachtung würde ein echtes Signal
mit wegrechnen. **Die Nachbarkorrektur senkt den Tiefdezil-Bias um 60 %** und drückt
die Dürre-Fehlalarme von 90 % auf 68 %, bei etwas geringerer Trefferquote
(Sprung r = 0,3: 0,63 statt 0,69). Das ist Wetzels Vorschlag in
Residuenform, und im Prüfstand der beste Kompromiss.

### Echte Kandidaten

370 der 3.207 Messstellen liegen in mindestens zwei von drei Familien über der
Schwelle und haben einen datierbaren Bruch (`kandidaten_konsens.csv`). Nur 43
davon standen auf der bisherigen Liste der 186. Von den unveränderten Wirten
erfüllen 4,3 % die Regel.

Anteil je Behörde: LHW 19 %, HLNUG 15 %, LUNG 15 %, TLUBN 14 %, LUBW 13 %,
LfU 11 %, LfULG 6 %, NLWKN 3 %, SenUMVK 2 %, LANUV 1 %.

**Berlin fällt fast vollständig heraus**: 2 der 70 Berliner Messstellen in
Raum 13 sind Konsens-Kandidaten, 27 standen auf der alten Liste, 16 haben
Treffer in zwei Familien, aber keinen datierbaren Bruch. Ein Einfluss, der
schon vor 2013 bestand, hat im Testfenster keinen Beginn. Die Bruchbedingung
findet neue Eingriffe, keine dauerhaften.

**Zwei Drittel der datierten Brüche liegen 2017–2018.** Das passt eher zum
Beginn der Dürre als zu Eingriffen. Die Liste ist ein Screening für
Fallstudien, keine Zuordnung.

## Was daraus folgt

1. Ein menschlicher Einfluss unter etwa 40 cm Sprunghöhe ist in GEMS-GER mit
   diesen Verfahren nicht verlässlich von natürlicher Variabilität zu trennen.
2. PCA-Referenzen nur außerhalb der Stichprobe anpassen.
3. Für Sommerabsenkungen, also den typischen Entnahmefall, fehlt ein
   geeigneter Score. Nächster Schritt: Änderung der Jahresamplitude nach dem
   Beginn gegen davor.
4. Der Tiefstand-Bias lässt sich über Nachbarn, nicht über die Vorhersage
   abfangen.
5. Dauerhafte Einflüsse wie in Berlin brauchen einen anderen Zugang als
   Bruchtests, etwa den Fall „Einfluss schon im Training“ mit dem eigenen
   Wasserhaushaltsmodell.

## Reproduzieren

```bash
python analysis/pruefstand.py --npz gems_ger_v5_wochen.npz \
  --predictions model_performance/median_predictions.csv.gz \
  --perf model_performance/model_performance_single.csv \
  --static static/static_features_MW_1toMW_3207.csv \
  --candidates output/anomaly_candidates_single.csv --output output
```

Die Wochenmatrix entsteht mit `analysis/build_weekly_matrix.py` aus
`dynamic/MW_*.csv`. Der ganze Lauf dauert etwa sechs Minuten, die Abbildungen
zeichnet `analysis/pruefstand_abbildungen.py`. Einstieg und Ablauf für eigene
Messnetze: [`LEITFADEN.md`](LEITFADEN.md).

## Nachtrag 1: Saisontest

Festgelegt am 08.12.2026, **bevor** er gerechnet wurde. Anlass: Für die
Sommerabsenkung schlug kein Bruchtest an, weil sie die Jahresform ändert und
nicht das Niveau.

### Score

Für jedes hydrologische Jahr y (November bis Oktober) im Testfenster mit
mindestens 13 Wochen in beiden Halbjahren:

D_y = Mittel des Residuums im Sommerhalbjahr (Mai bis Oktober)
minus Mittel im Winterhalbjahr (November bis April).

Das ergibt zehn Werte, hydrologische Jahre 2013 bis 2022. Für jede Teilung
mit erstem „Nachher“-Jahr k = 2015 bis 2021:

t_k = (Mittel D vorher − Mittel D nachher) / (s_p · √(1/n₁ + 1/n₂)),

s_p ist die gepoolte Standardabweichung innerhalb der beiden Abschnitte, also
nicht über einen möglichen Bruch hinweg geschätzt (Lehre aus der
CUSUM-Protokollfassung). **Score = max_k t_k**, einseitig: gesucht wird ein
Sommer, der nach dem Bruch tiefer liegt als vorher, relativ zum Winter. Das
k mit dem höchsten t ist das geschätzte erste betroffene Jahr.

Die Halbjahre kommen aus der hydrologischen Praxis, nicht aus der Form des
eingebauten Signals.

### Robustheitsvariante

Damit der Score nicht nur das eigene Signal wiedererkennt, kommt ein vierter
Signaltyp dazu, **frühe Entnahme**: wie die Sommerabsenkung, aber in den
Kalenderwochen 14 bis 30 (April bis Juli). Der Typ wird hinten an die Liste
gehängt, die Signale der bisherigen drei Typen bleiben dadurch identisch.

### Maße

Wie bisher: AUC, Trefferquote bei 5 % Fehlalarm, Bootstrap über Wirte, für
alle sechs Residuengeber und alle vier Signaltypen. Sprung und Trend zeigen,
wie selektiv der Score ist. Beginnfehler in Jahren: wahres erstes Jahr ist das
erste hydrologische Jahr, dessen Sommerhalbjahres-Mittel des Signals mindestens
10 % seines größten Sommerhalbjahres-Mittels erreicht. Für die neuen Zeilen
läuft ein eigener Zufallsstrom (Saat + 4), damit alle bisherigen Zahlen
unverändert bleiben.

### Saison-Kandidaten

Alle Messstellen werden bewertet. Familien: Modell = CNN minus Nachbarn (im
ersten Lauf der beste Kompromiss), PCA = PCA außerhalb der Stichprobe (die
Originalfassung nimmt Signal auf), Region = Regionsmedian. Saison-Kandidat ist,
wer in mindestens zwei der drei Familien über der 5-%-Schwelle liegt.
Geschätztes erstes Jahr: Median der Familien mit Treffer. Die Liste steht
getrennt von der Konsensliste des ersten Laufs.

### Ergebnisse des Saisontests

Gerechnet mit `analysis/pruefstand.py`, alle Zahlen in
`pruefstand_ergebnisse.csv` (Score `saison`), Kurven in `saisontest.png`. Die
240 Zeilen des ersten Laufs sind dabei auf die letzte Stelle unverändert
geblieben. (Die gestern verschickte Tabelle stammte aus den Arbeitszellen;
deren Bootstrap-Intervalle wichen um bis zu 0,007 vom Skript ab, die
Punktwerte nicht. Ab jetzt ist die Tabelle die Skriptausgabe.)

Trefferquote bei 5 % Fehlalarm:

| Signal, r | CNN | CNN − Nachbarn | PCA außerhalb | PCA wie Lehr | Regionsmedian | zum Vergleich: CNN-Abweichungsmaß |
|---|---|---|---|---|---|---|
| Sommer 0,03 | 0,21 | 0,29 | 0,27 | 0,27 | 0,19 | 0,11 |
| Sommer 0,1 | 0,48 | 0,60 | 0,56 | 0,54 | 0,41 | 0,20 |
| Sommer 0,3 | 0,84 | 0,89 | 0,87 | 0,84 | 0,77 | 0,48 |
| Frühe Entnahme 0,1 | 0,50 | 0,62 | 0,58 | 0,56 | 0,43 | 0,19 |
| Frühe Entnahme 0,3 | 0,85 | 0,89 | 0,88 | 0,86 | 0,78 | 0,45 |
| Sprung 1 | 0,03 | 0,04 | 0,03 | 0,03 | 0,03 | 0,98 |
| Trend 1 | 0,26 | 0,37 | 0,34 | 0,29 | 0,25 | 0,97 |

**Der Saisontest findet Sommerabsenkungen dreimal so oft** wie das
Abweichungsmaß: bei r = 0,1 (im Median 36 cm Spitzenabsenkung) 60 % statt
20 %, bei r = 0,3 bis zu 89 %. **Er erkennt nicht nur das eigene Signal**: Die
frühe Entnahme (April bis Juli) wird genauso gut gefunden. **Er ist
selektiv**: Sprünge bleiben auf Zufallsniveau, Trends schlagen erst bei r = 1
in einem Viertel bis gut einem Drittel der Fälle an. **Er datiert**: ab r = 0,1
liegt der Median des Fehlers bei 0 Jahren, 52 % bis 64 % der Treffer treffen
das erste betroffene Jahr exakt, bei r = 0,3 69 % bis 78 %. Am besten
schneiden CNN minus Nachbarn und die PCA-Referenz ab.

**Dürrejahre stören ihn kaum.** Die 81 Fehlalarme je Geber unter den
unveränderten Wirten verteilen sich über alle möglichen Bruchjahre; auf 2018
entfallen 9 bis 12, keine Häufung wie beim Bruchtest.

**Gegenprüfung:** Eine unabhängige Zweitimplementierung (Gruppierung mit
pandas, t-Test aus scipy) ergibt an 60 zufälligen Messstellen dieselben Scores
(größte Abweichung 9e-16) und dieselben Jahre.

### Saison-Kandidaten im echten Netz

120 Messstellen schlagen in mindestens zwei der drei Familien an
(`kandidaten_saison.csv`). **Das ist kaum mehr, als Fehlalarme erwarten
lassen**: Unter den unauffälligen Wirten erfüllen 3,5 % die Regel, unter den
übrigen Messstellen in denselben Räumen 4,2 % (63 von 1.494, erwartet 53). Die
drei Familien schlagen an denselben Messstellen an, deshalb senkt „zwei von
drei“ die Fehlalarmrate nur von 5 % auf 3,5 %. Ein flächiges Saisonmuster
gibt es nicht.

**Örtlich gibt es zwei Häufungen**, die auch nach Korrektur für 34 getestete
Gruppen (Behörde × Raum mit mindestens 20 Messstellen, Bonferroni-Schwelle
0,0015) bestehen:

| Gruppe | Saison-Kandidaten | erwartet bei 3,5 % | p | Lage |
|---|---|---|---|---|
| NLWKN, Raum 13 | 11 von 73 | 2,6 | 5e-5 | um Gifhorn (3) und um Nordhorn/Lingen (7), eine weitere bei 53,1° N 7,4° O |
| TLUBN, Raum 52 | 5 von 21 | 0,7 | 7e-4 | im Werratal um Vacha und Bad Salzungen |

Alle elf niedersächsischen Kandidaten sind Wirte, also Messstellen, an denen
das CNN gut funktioniert und die sonst nirgends auffallen. Ein trockeneres
Sommerklima vor Ort erklärt die Häufungen nicht: Derselbe Saisontest auf den
HYRAS-Niederschlag, gegen den Median des Raums, ergibt für die elf
Messstellen im Median das 12. Perzentil ihres Raums, für die fünf Thüringer
das 18. Perzentil. Dort wurden die Sommer also eher relativ feuchter.

Der Landkreis Gifhorn gehört zu den am stärksten beregneten Kreisen
Deutschlands ([Faktenblatt Zusatzwasser, Niedersachsen](https://www.umwelt.niedersachsen.de/download/150212/Faktenblatt_Zusatzwasser.pdf)). Das macht Beregnung zu einer naheliegenden Hypothese, aber nicht
zu einem Befund: Landnutzungsänderung, Dränung oder Förderung sind genauso
denkbar. Beide Häufungen sind Kandidaten für die erste Fallstudie, mit
Rückfrage bei Landkreis, Landwirtschaftskammer oder Wasserversorger.

### Was daraus folgt (Nachtrag)

1. Für saisonale Entnahmen ist der Saisontest das Mittel der Wahl, zusammen
   mit CNN minus Nachbarn oder der PCA-Referenz als Erwartung.
2. Er ist ab r = 0,03 (im Median rund 20 cm) messbar besser als Zufall und ab
   r = 0,1 in mehr als der Hälfte der Fälle erfolgreich, eine Stufe früher als
   jeder andere Test.
3. Die Mehrheitsregel über Familien bringt wenig, weil die Familien dieselben
   Messstellen markieren. Eine Kandidatenliste ist erst im Vergleich mit der
   Fehlalarmrate der Wirte aussagekräftig, und eine örtliche Häufung sagt mehr
   als die Liste selbst.

# DRIFT_ANALYSIS — 16.16 Fixed-Point Drift, Herleitung der Fix-Konstante

## 1. Drift-Quelle (identifiziert)

`src/core_sim_sf.c`, Zeile 33 (vor Fix):

```c
#define SF_TICK_FRAC      1311      /* 16.16: 1/50 s */
```

Alle 7 Integrationsstellen (Spieler x/y, Bullets x/y, Gegner x, Partikel x/y)
benutzen `sf_fix_mul(v, SF_TICK_FRAC)` = `(int32)((int64)v * 1311 >> 16)`.

1 Tick soll `v * (1/50)` in 16.16 addieren. Exakt waere das
`65536/50 = 1310.72` Ulp — nicht darstellbar, also gerundet auf 1311.

**Faktorfehler pro Tick:** `1311/65536 - 1/50 = +0.0000042724609375`.

## 2. Drift-Nachweis (berechnet, calculator-verifiziert)

Bei konstantem `vx = 160 px/s` (SF_WALK_SPEED) ueber 200 s = 10000 Ticks:

- Der Faktorfehler allein ergibt `160 * 4.27246e-6 * 10000 = 6.836 px`.
- Der Regressionstest misst **6.8359 px** einschliesslich der Rundung jeder
  16.16-Integration.
- Der Drift skaliert linear mit vx (20 px/s -> 0.8544 px, 480 px/s -> 20.5078 px).

## 3. Fix: hochpraezise Konstante

Anforderung: Faktor K/2^N ~= 1/50 mit K, 2^N so klein wie moeglich fuer C89
(int64-Produkt, arithmetischer Shift, kein float).

- 2^26 = 67108864;  67108864/50 = **1342177.28**  ->  K = 1342177 (naechste Ganzzahl)
- Genauigkeit: `1342177/2^26 - 1/50 = -4.172325134277344e-9` pro Tick.
- Faktor ~1024x genauer als 1311 (4.272e-6 / 4.172e-9 = 1024.0)
- 26 statt 16 Shift-Bits: das Produkt `v * 1342177` bleibt in int64
  (max vx ~ 480 px/s = 31.4e6 Ulp -> Produkt ~ 4.2e13 << 9.2e18).

Implementierung (core_sim_sf.c, neu):

```c
#define SF_TICK_NUM       1342177   /* hochpraezise Zaehler: 1342177/2^26 ~= 1/50 */
#define SF_TICK_SHIFT     26
#define sf_tick_step(v)   ((fix16_t)(((int64_t)(v) * SF_TICK_NUM) >> SF_TICK_SHIFT))
```

Ersetzt alle 7 `sf_fix_mul(v, SF_TICK_FRAC)`-Aufrufe. `SF_TICK_FRAC` bleibt
als Referenz-#define (nur noch in Kommentar/Doku).

## 4. Ergebnis (Regressionstest `tests/drift_test.c`)

| vx | max|ALT-ideal| | max|FIX-ideal| | Verbesserung |
|---|---|---|---|
| 160 px/s (Spieler) | 6.8359 px | **0.0305 px** | 224x |
| 480 px/s (laser) | 20.5078 px | **0.0915 px** | 224x |

Durch die pro-Tick-Trunkierung haengt das gemessene Ergebnis auch von der
Geschwindigkeit und Richtung ab. Der Test deckt jetzt 7 Geschwindigkeiten
jeweils positiv und negativ ab. Er verlangt <= 10000 Ulp und mindestens 10x
weniger Abweichung als ALT; alle 14 Faelle muessen diese Kriterien erfuellen.

## 5. Grenzen / Restrisiko

- Der Faktorfehler ist systematisch; zusaetzlich quantisiert jede Integration
  auf 16.16. Der Regressionstest prueft beide Bewegungsrichtungen, da ein
  arithmetischer Rechts-Shift bei negativen Werten anders rundet.
- Keine andere Drift-Quelle im Sim-Loop gefunden: s. Grep-Scan in CHANGES.md
  (alle uebrigen Divisionen sind auf Konstanten/Integer-Geometrie, nicht
  zeitaufsummiert).

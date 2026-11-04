# WUG Design Bible & Emotions (v0.3.3)

Referenz-Zeichnung: `ref/different style of wugs.png` ("WHICH WUG ARE YOU TODAY?")

## 1. Wug-Emotionen / Stile & Farbpaletten

| Mood-Typ | Name / Ref | Farbe (Palette) | Silhouette / Vektor-Merkmal | Spiel-Zustand |
|---|---|---|---|---|
| **0** | `small wug` / `happy wug` | Himmelblau `#50A8E0` (Default) | Klassische runde Berko-Form, Zwinkern / Frohes Auge `^` | `WUG_ST_WADDLE` |
| **1** | `tired wug` | Muedes Pastellblau `#4878A0` | **Sitzend** (Bauch am Boden, Beine nach vorne gestreckt!), Schnabel haengend | `WUG_ST_COOLDOWN` (Erschoepft) |
| **2** | `existential wug` | Tiefschwarz/Dunkellila `#181024`, Auge weiss/blitzend | Geduckt, kleine Gewoelkwolke ueber dem Kopf, existenzielle Panik | `WUG_ST_FLEE` (Verletzt auf der Flucht) |
| **3** | `party wug` | Neon-Cyan `#00FFFF` & Partyhut-Vektor | Nach oben gestreckter Koerper, Partyhut mit Bommel, Konfetti-Partikel | Bei Highscore / Wave-Clear |
| **4** | `business wug` | Marineblau `#284068` & Krawatten-Vektor | Aktentasche, Krawatten-Vektor am Hals | `WUG_ST_STOP` (Begutachtet den Spieler) |
| **5** | `academic wug` | Dunkelblau `#304870` & Doktorhut (Mortarboard) | Talar-Umhang, Quaste schwingt | Spezial-Spawn |
| **6** | `laser charge` | Gluehend Rot-Orange `#FF3020` -> Neon-Cyan Blau | Vektor-Umriss zeichnet sich schrittweise nach (Rundum-Laser-Effekt), Auge leuchtet blau | `WUG_ST_CHARGE` / `FIRE` |
| **7** | `ghost wug` | Aetherisches Geisterblau `#80C0FF` | Schwebender Vektor-Umriss mit blauen Augen, steigt in den Himmel auf | `WUG_ST_DYING` / Trampel-Tod |

## 2. 2D Vektor-Rendering & Watschelgang
- Vektor-Polygon mit Ganzzahl-Arithmetik (Zero Float) fuer saubere Amiga/PC-Paritaet.
- Watschel-Animation wippt im Rhythmus des PAL-Ticks mit Bein-Spreizung und alternierendem Heben/Senken.
- Wenn der Spieler auf den Wug springt (Stomp / Headbutt), steigt der `ghost wug` nach oben auf.


---
name: kiwi-hotfix-loop
title: Kiwi-Handoff-Loop (Slim-Snapshot → Hotfix)
description: Der wiederkehrende Handoff an kiwi secure (KI-Sandbox OHNE C-Compiler): Slim-Snapshot bauen, Hotfix-Paket empfangen, MSVC-Build, Smoke-Test. Aktivieren bei "kiwi-Chat", "Slim-Snapshot", "Hotfix", "Handoff an kiwi", "MISSING_FILES" oder "SF_TESTAPI_HOTFIX".
---
# Kiwi-Handoff-Loop

kiwi secure = KI-Sandbox **ohne C-Compiler** (nur schreiben, nie bauen).
Der komplette Injector (~3,1 MB) sprengt kiwis 1-MB-Anhang-Limit ⇒
**Slim-Snapshot** (~100 KB) als einziger Anhang, Hotfix als Rückweg.

## 4 Phasen auf einen Blick
| Phase | Wer | Deliverable |
|---|---|---|
| A — Snapshot bauen | VS Code-Agent | `STRUDELFORCE_SLIM_kiwi.py` (SHA-256 grün, < 850 KB) |
| B — Chat-2 eröffnen | Tretboot | NEUER Chat, EIN Anhang, Prompt aus `docs/kiwi_prompt_chat2.txt` |
| C — Implementierung | kiwi secure | `SF_TESTAPI_HOTFIX_001.py` (< 100 KB, Vollversionen + HOTFIX.md) |
| D — Build & Test | VS Code-Agent | `strudelforce_testapi.exe`, Smoke-Test, MCP-Test, Log-Einträge |

## Die 5 Eisen-Regeln
1. **Neuer kiwi-Chat pro Handoff** — der alte Chat hängt die 3,1-MB-Datei
   an jede Nachricht ⇒ Limit immer gesprengt.
2. **Genau EIN Anhang**: der Slim-Injector. Werkzeug "Code ausführen" an.
3. **Nur Vollversionen, nie Partial-Patches** — jeder Hotfix enthält die
   geänderten/neuen Dateien komplett.
4. **Jedes Paket hat eine HOTFIX.md** (Changelog, Patch-Ordnung,
   exakter Build-Befehl, Erster-Testlauf-Checkliste).
5. **Sandbox-Wipe in kiwi** ⇒ Mega-Atomic-Call-Regel aus AGENTS.md;
   jeder Zyklus startet mit Bootstrap aus dem Snapshot.

## Fehl-Datei-Protokoll
kiwi liefert `MISSING_FILES.md` als Text ⇒ VS Code-Agent packt
**Mikro-Hotfix** (1–3 Dateien, < 20 KB) und hängt ihn an.

## Details (on-demand laden)
`references/kiwi_handoff_phases.md` — komplette Phasen A–D mit
Dateigruppen A–F, Check-Loop, Hard-Cut-Reihenfolge, Review-Pflichten,
Risiko-Tabelle und der exakten Smoke-Test-Kommandozeile.

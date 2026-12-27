# Changelog v0.3.1

Generiert am 2026-11-11 aus `git log v0.3.0..HEAD` (25 Commits).
Gruppe-Zuordnung nach Subject-Prefix (feat/fix/docs) bzw. Inhalt; chore-Commits
nach Inhalt eingeordnet (Scripts → Features, Projekt-Settings → Docs).

## Features

- v0.3.2: WUG implementation complete, Amiga audio known issue documented, token conservation (91403c8)
- v0.3.2: Add WUG enemy sprites and Amiga dispatcher (WADDLE/FIRE states) (e750919)
- feat(wug): add WUG Emotionen & Design-Bible updates (8d9febb)
- feat(amiga): p61_init-D0-Fix & RetroArch test tools (fd02630)
- feat(audio): add SID player implementation & oracle (359491a)
- chore: add RetroArch & ADF verification scripts (478dff1)
- release(v0.3.1): add Linux x64 support, pure binary ZIP packaging & polished changelog (e8d86af)
- release(v0.3.1): first bootable Amiga ADF test version, Star Wars 3D crawl engine, full Captain's Log in credits & wiki sync (b4e73a4)
- feat(parity): 3-Phase Star Wars crawl ('THE WUG'), hardware detection (OCS/AGA), clean shell loader, Paula DMA audio fix, and PC controls overhaul (11232cd)
- feat(v0.3.1): 'THE WUG' Star Wars 3D Story Crawl, Verbose Shell loader, Paula DMA audio & Amiga-PC parity (1095059)
- release(v0.3.1): Amiga-Boot-Fix, interaktive Credits-Szene & De-Dimming aller Ueberschriften (0ebf804)
- feat(v0.3.1): Amiga-first parity, CIA-A keyboard, Paula DMA sound, StrudelOS boot banner & curated soundtrack (8ebf6a0)
- feat(amiga): Parity v0.3.1 - State machine (Cracktro, Turrican menu, loading bar), Paula P61 audio, WinUAE floppy sounds (6e9ec80)
- feat(amiga): Fix Kickstart 1.3 ADF boot (OFS + boot1x) & update README to v0.3.1 (2c37dfe)
- feat(amiga): Bare-Metal M68K build, repo cleanup, unified CI & Wug spec (2d5adf4)

## Fixes

- FIX: SID audio playback enabled via build wiring (t_5c8fce8f). Includes src/sid_player.c and related tests/tools. (e76262c)
- SID playback: Root-Cause & Fix — Build-Wiring + WAV-Verifikation (t_5c8fce8f) (58bfee8)
- fix(linux): define _DEFAULT_SOURCE, _POSIX_C_SOURCE and sleep_ms for C99 build (04b8fbe)
- fix(wiki): handle read-only git object deletion on Windows in sync_wiki.py (7b2085c)
- fix(amiga,ci): Fix GitHub CI workflows, Amiga jump/input, Paula P61 crash & vector corruption, Turrican 2x tempo, 50Hz credits, and animated sprites (7845bdc)

## Docs

- docs: add Workflow Essay & MCP bundle (f68ecb2)
- v0.3.2: Add WUG Post-Mortem with humor (c754546)
- TODO: Update WUG status - Sprites & Amiga dispatcher complete (45f1063)
- docs(release): polish release notes v0.3.1, add quickstart table & wire body_path in workflow (907b48b)
- chore: update VSCode settings (8af6cfe)

---
Summe: 25 Einträge (15 Features / 5 Fixes / 5 Docs). Alle Hashes 7-stellig.

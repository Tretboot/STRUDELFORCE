#!/usr/bin/env python3
"""gen_sources.py - regenerates every file whose extension the Kiwi sandbox does NOT persist
(.h, Makefile, .strudel, .vscode/*) and applies idempotent patches to legacy files.

Kiwi Lesson #1: only .c .py .md .txt .json .zip (+.png) survive between tool calls.
So headers/Makefile live here as text and are materialised right before packing.

  python3 tools/gen_sources.py <workspace_root>
"""
import os, sys, re

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
def w(rel, txt):
    p = os.path.join(ROOT, rel); os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    open(p, "w", newline="\n").write(txt.lstrip("\n")); print("gen", rel)

w("src/tfmx_player.h", r"""
/* tfmx_player.h - unified shim */
#ifndef TFMX_PLAYER_H
#define TFMX_PLAYER_H
#include "strudelforce.h"
#endif
""")



w("src/mod_player.h", r"""
/* mod_player.h - unified shim */
#ifndef MOD_PLAYER_H
#define MOD_PLAYER_H
#include "strudelforce.h"
#endif
""")



w("src/sf_mixer.h", r"""
/* sf_mixer.h - unified shim */
#ifndef SF_MIXER_H
#define SF_MIXER_H
#include "strudelforce.h"
#endif
""")



w("src/sid_header.h", r"""
/* sid_header.h - PSID/RSID header parser (playback: see docs/ROADMAP_AUDIO.md) */
#ifndef SID_HEADER_H
#define SID_HEADER_H
#include <stdint.h>
typedef struct {
    uint8_t rsid; uint16_t version, data_offset, load_addr, init_addr, play_addr, songs, start_song, flags;
    uint32_t speed; char name[33], author[33], released[33];
} SidHeader;
int sid_header_parse(SidHeader *h, const uint8_t *buf, uint32_t size);
#endif
""")

# ---------------------------------------------------------------- Makefile
w("Makefile", r"""
# ============================================================================
# STRUDELFORCE Consolidated Makefile (Post-Defragmentation)
#
# Monolithische Modul-Struktur (unter 15 C-Dateien):
#   - src/engine_core.c      : 2.5D Voxel Render, Amiga OCS/AGA HW, Retro Intro
#   - src/soundengine_core.c : TFMX, MOD, Cyber-Paula, Strudel, Game SFX, Mixer
#   - src/game_logic.c       : 16.16 Fixed-Point Physik, 3 Leben, Waffen, Kampagne
#   - src/gui_main.c         : Win32 GDI 2.5D GUI (strudelforce_v0.1)
#   - src/game_main.c        : 50Hz ANSI/ASCII Terminal Game (strudelforce_game)
#   - src/main_pc.c          : Raylib 2.5D Frontend
#   - src/test_suite.c       : Konsolidierter Headless Integrationstest
# ============================================================================
CC      ?= gcc
CFLAGS  ?= -std=c99 -Wall -Wextra -O2 -Isrc -DENABLE_SID   # SID-Playback (t_5c8fce8f)
C89FLAGS = -std=c89 -pedantic -Wall -Wextra -Wno-long-long -Isrc -fsyntax-only
LDFLAGS ?= -lm
PY      ?= python3
# Extension-Aufruf (make -j4 program=<out>) baut den Amiga-Port statt der PC-Targets:
ifdef program
.DEFAULT_GOAL := program
endif

M68K_CC     ?= m68k-amigaos-gcc
M68K_CFLAGS ?= -m68000 -O2 -fomit-frame-pointer -Wall -Isrc -DM68K -DAMIGA
M68K_LDFLAGS?= -s

AMIGA_DIST  ?= amiga_dist
AMIGA_MUSIC ?= $(AMIGA_DIST)/music
ADF_TOOL    ?= $(PY) -m amitools.tools.xdftool
AMIGA_SRCS  = src/amiga_hw.c src/core_sim_sf.c src/voxel_render.c src/biomes.c src/tfmx_player.c src/amiga_music.c

GUI_SRCS  = src/gui_main.c src/game_logic.c src/level_engine.c src/soundengine_core.c src/engine_core.c src/sid_player.c
GAME_SRCS = src/game_main.c src/game_logic.c src/level_engine.c src/soundengine_core.c src/engine_core.c src/sid_player.c
TEST_SRCS = src/test_suite.c src/game_logic.c src/level_engine.c src/soundengine_core.c src/engine_core.c src/sid_player.c

.PHONY: all game gui test c89_check clean help verify stage_amiga_music amiga_bin amiga_adf

all: game gui test

help:
	@echo "make all          - Baut Spiel, GUI und Testsuite"
	@echo "make game         - 50Hz Terminal Frontend (strudelforce_game)"
	@echo "make gui          - Win32 2.5D Voxel GUI (strudelforce)"
	@echo "make test         - Fuehrt die konsolidierte Testsuite aus"
	@echo "make c89_check    - Prueft strict C89 Syntax der Kernmodule"
	@echo "make verify       - Fuehrt alle Python-Oracles und Selftests aus"
	@echo "make sid_render   - SID-Turrican_1 -> sid_turrican1.wav (Peak/RMS-Pruefung) "
	@echo "make sid_hashtest - 6502-Trace-Hash gegen tools/sid_oracle.py"
	@echo "make stage_amiga_music - Staged Amiga TFMX Musik nach amiga_dist/music"
	@echo "make amiga_bin    - Baut 68k Amiga Binary (strudelforce.amiga)"
	@echo "make amiga_adf    - Baut bootfaehiges 880 KB Amiga Floppy Image (strudelforce.adf)"

ifeq ($(OS),Windows_NT)
WINMM ?= -lwinmm
else
WINMM ?=
endif

gui: $(GUI_SRCS)
	$(CC) $(CFLAGS) $(GUI_SRCS) -o strudelforce -lgdi32 -lwinmm -luser32 $(LDFLAGS)

game: $(GAME_SRCS)
	$(CC) $(CFLAGS) $(GAME_SRCS) -o strudelforce_game $(WINMM) $(LDFLAGS)

test: $(TEST_SRCS)
	$(CC) $(CFLAGS) $(TEST_SRCS) -o test_suite $(LDFLAGS)
	./test_suite

# SID-Playback (t_5c8fce8f): Standalone-Render -> WAV (Peak/RMS-Verifikation) +
# 6502-Trace-Hash gegen tools/sid_oracle.py (Turrican_1 = 3FE56CE1 / Turrican_2 = A2C378E2).
sid_render:
	$(CC) $(CFLAGS) src/sid_rendertest.c src/sid_player.c -o strudelforce_sid_render $(LDFLAGS)
	./strudelforce_sid_render ref/Turrican_1.sid 1 5 sid_turrican1.wav

sid_hashtest:
	$(CC) $(CFLAGS) src/sid_hashtest.c src/sid_player.c -o strudelforce_sid_hashtest $(LDFLAGS)
	./strudelforce_sid_hashtest ref/Turrican_1.sid 1 500
	./strudelforce_sid_hashtest ref/Turrican_2.sid 1 500

c89_check:
	$(CC) $(C89FLAGS) src/game_logic.c src/level_engine.c src/soundengine_core.c src/engine_core.c

verify:
	$(PY) tools/selftest.py
	$(PY) verify_core_sim.py

stage_amiga_music:
	$(PY) tools/stage_amiga_music.py

# Amiga-Port = eigenstaendiges Projekt amiga/ (m68k-amiga-elf-gcc der Bartman/Architect-Extension,
# -nostdlib, Smith-Kern src/game_logic.c). Die alte AMIGA_SRCS/Schwarm-Kern-Variante baute nach dem
# Merge nicht mehr (Typ-Konflikt GameState) und ist durch dieses Target ersetzt.
# `program` wird vom compile-Task der VS-Code-Extension gerufen (make -j4 program=...).
.PHONY: program
program:
	$(MAKE) -C amiga

amiga_bin: program
	$(PY) -c "import shutil; shutil.copyfile('amiga/out/a.exe','strudelforce.amiga')"

amiga_adf:
	$(PY) tools/build_amiga_adf.py

clean:
	rm -f *.o *.obj strudelforce strudelforce.exe strudelforce_game strudelforce_game.exe test_suite test_suite.exe \
	strudelforce_sid_render strudelforce_sid_hashtest strudelforce_sid_render.exe strudelforce_sid_hashtest.exe \
	strudelforce.amiga strudelforce.adf sid_turrican1.wav
""")

# Makefile: BOM-frei + LF (wie im Git-Blob; w() schreibt bereits LF).


# ---------------------------------------------------------------- songs (one text, every game)
w("user_music/dream_world.strudel", 'note("<c3 e3 g3 c4> [g3 e3] <a3 f3> [g3 ~ g3 b3]")\n')
w("user_music/great_bath_tribute.strudel", 'note("<c3 eb3 g3 f3> [g3 c4 eb4 g4]*2 <ab2 bb2 c3 d3>")\n')
w("user_music/hive_drive.strudel", 'note("c2 [c2 eb2] [f2 g2] <bb2 [g2 f2]>")\n')

w(".vscode/tasks.json", r"""
{
  "version": "2.0.0",
  "tasks": [
    {
      "label": "compile",
      "type": "shell",
      "windows": {
        "command": "${command:amiga.bin-path}\\gnumake.exe",
        "options": {
          "cwd": "${workspaceRoot}",
          "env": {
            "PATH": "${env:PATH};${command:amiga.bin-path}\\opt\\bin;${command:amiga.bin-path}"
          }
        }
      },
      "command": "make",
      "options": {
        "cwd": "${workspaceRoot}",
        "env": {
          "PATH": "${env:PATH}:${command:amiga.bin-path}/opt/bin:${command:amiga.bin-path}"
        }
      },
      "args": [
        "-j4",
        "program=${config:amiga.program}"
      ],
      "problemMatcher": [
        {
          "base": "$gcc",
          "fileLocation": "absolute"
        }
      ],
      "presentation": {
        "echo": true,
        "reveal": "silent",
        "focus": false,
        "panel": "shared",
        "showReuseMessage": false,
        "clear": true
      },
      "group": {
        "kind": "build",
        "isDefault": true
      }
    },
    {"label": "SF: verify (oracles)", "type": "shell", "command": "make verify", "group": "test"},
    {"label": "SF: c89_check", "type": "shell", "command": "make c89_check", "problemMatcher": ["$gcc"]},
    {"label": "SF: c_vs_oracle", "type": "shell", "command": "make c_vs_oracle", "problemMatcher": ["$gcc"]},
    {"label": "SF: amiga_adf", "type": "shell", "command": "make amiga_adf", "problemMatcher": ["$gcc"]},
    {"label": "SF: kiwi pack", "type": "shell", "command": "python3 tools/kiwi_handoff.py pack ."}
  ]
}
""")
w(".vscode/launch.json", r"""
{
  "version": "0.2.0",
  "configurations": [
    {
      "type": "amiga",
      "request": "launch",
      "preLaunchTask": "compile",
      "name": "Amiga 500 (STRUDELFORCE)",
      "config": "A500",
      "program": "${workspaceFolder}/${config:amiga.program}",
      "kickstart": "${config:amiga.rom-paths.A500}",
      "internalConsoleOptions": "openOnSessionStart"
    }
  ]
}
""")
# Kickstart-ROM-Pfad: localen Kickstart-Ordner verwenden, falls vorhanden,
# sonst Platzhalter (Nutzer traegt seinen Pfad ein).
_kick_candidates = [
    os.path.join(ROOT, "Kickstart", "kick34005.A500"),
    os.path.join(ROOT, "Kickstart", "kick37175.A500"),
]
_kick = next((c for c in _kick_candidates if os.path.isfile(c)),
             "PFAD_ZUM_KICKSTART_1_3_ROM_EINTRAGEN")
_kick_json = _kick.replace("\\", "/")
w(".vscode/settings.json", r"""
{
  "amiga.program": "amiga/out/a.exe",
  "amiga.rom-paths.A500": "__KICK__"
}
""".replace("__KICK__", _kick_json))
w(".vscode/amiga.json", r"""
{
  "includePath": ["${workspaceFolder}", "${workspaceFolder}/src"],
  "defines": ["M68K", "AMIGA"]
}
""")
w(".vscode/extensions.json", r"""
{
  "recommendations": [
    "BartmanAbyss.amiga-debug",
    "ms-vscode.cpptools"
  ]
}
""")
print("GEN_DONE")

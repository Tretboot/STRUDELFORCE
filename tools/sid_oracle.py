#!/usr/bin/env python3
"""sid_oracle.py - 6502 + SID-Register-Trace Referenz (Oracle fuer src/sid_player.c).
Usage: python tools/sid_oracle.py ref/Turrican_1.sid [song] [frames]
Gibt pro Frame die SID-Schreibzugriffe (Anzahl) und einen FNV-Hash des Register-Traces aus.
Nur dokumentierte Opcodes (+ wenige Standard-Illegals sind NICHT enthalten -> Abbruch mit Meldung)."""
import struct, sys

class CPU:
    def __init__(s, mem, sidw):
        s.m = mem; s.sidw = sidw
        s.a = s.x = s.y = 0; s.sp = 0xFF; s.pc = 0
        s.c = s.z = s.i = s.d = s.v = s.n = 0
        s.cycles = 0
    def rd(s, a):
        a &= 0xFFFF
        if a == 0xD012: return (s.cycles >> 6) & 0xFF
        return s.m[a]
    def wr(s, a, v):
        a &= 0xFFFF
        s.m[a] = v & 0xFF
        if 0xD400 <= a <= 0xD41C: s.sidw(a - 0xD400, v & 0xFF)
    def push(s, v): s.m[0x100 + s.sp] = v & 0xFF; s.sp = (s.sp - 1) & 0xFF
    def pull(s): s.sp = (s.sp + 1) & 0xFF; return s.m[0x100 + s.sp]
    def nz(s, v): v &= 0xFF; s.z = int(v == 0); s.n = v >> 7; return v
    def p(s, b): return s.c | s.z << 1 | s.i << 2 | s.d << 3 | b << 4 | 0x20 | s.v << 6 | s.n << 7
    def setp(s, v): s.c = v & 1; s.z = v >> 1 & 1; s.i = v >> 2 & 1; s.d = v >> 3 & 1; s.v = v >> 6 & 1; s.n = v >> 7 & 1
    def f8(s): v = s.rd(s.pc); s.pc += 1; return v
    def f16(s): lo = s.f8(); return lo | s.f8() << 8
    def adc(s, v):
        if s.d:
            lo = (s.a & 15) + (v & 15) + s.c
            if lo > 9: lo += 6
            hi = (s.a >> 4) + (v >> 4) + (lo > 15)
            s.z = int(((s.a + v + s.c) & 0xFF) == 0)
            s.n = (hi << 4) >> 7 & 1
            s.v = int((~(s.a ^ v) & (s.a ^ (hi << 4)) & 0x80) != 0)
            if hi > 9: hi += 6
            s.c = int(hi > 15); s.a = ((hi << 4) | (lo & 15)) & 0xFF
        else:
            r = s.a + v + s.c
            s.v = int((~(s.a ^ v) & (s.a ^ r) & 0x80) != 0)
            s.c = int(r > 255); s.a = s.nz(r)
    def sbc(s, v):
        if s.d:
            r = s.a - v - (1 - s.c)
            lo = (s.a & 15) - (v & 15) - (1 - s.c)
            hi = (s.a >> 4) - (v >> 4)
            if lo < 0: lo -= 6; hi -= 1
            if hi < 0: hi -= 6
            s.v = int(((s.a ^ v) & (s.a ^ r) & 0x80) != 0)
            s.c = int(r >= 0); s.nz(r)
            s.a = ((hi << 4) | (lo & 15)) & 0xFF
        else:
            s.adc_bin(v ^ 0xFF)
    def adc_bin(s, v):
        r = s.a + v + s.c
        s.v = int((~(s.a ^ v) & (s.a ^ r) & 0x80) != 0)
        s.c = int(r > 255); s.a = s.nz(r)
    def cmp(s, r, v):
        t = r - v; s.c = int(t >= 0); s.nz(t)
    def br(s, cond):
        o = s.f8()
        if cond:
            if o > 127: o -= 256
            s.pc = (s.pc + o) & 0xFFFF; s.cycles += 1
    def step(s):
        op = s.f8(); s.cycles += 2
        # Adressierungsmodus aus dem aaabbbcc-Schema
        cc = op & 3; bbb = op >> 2 & 7; aaa = op >> 5
        def ea(mode):
            if mode == 'imm': a = s.pc; s.pc += 1; return a
            if mode == 'zp': return s.f8()
            if mode == 'zpx': return (s.f8() + s.x) & 0xFF
            if mode == 'zpy': return (s.f8() + s.y) & 0xFF
            if mode == 'abs': return s.f16()
            if mode == 'abx': return (s.f16() + s.x) & 0xFFFF
            if mode == 'aby': return (s.f16() + s.y) & 0xFFFF
            if mode == 'inx':
                z = (s.f8() + s.x) & 0xFF; return s.m[z] | s.m[(z + 1) & 0xFF] << 8
            if mode == 'iny':
                z = s.f8(); return ((s.m[z] | s.m[(z + 1) & 0xFF] << 8) + s.y) & 0xFFFF
        if op == 0x00: s.pc += 1; s.push(s.pc >> 8); s.push(s.pc); s.push(s.p(1)); s.i = 1; s.pc = s.m[0xFFFE] | s.m[0xFFFF] << 8; return
        if op == 0x20: a = s.f16(); r = s.pc - 1; s.push(r >> 8); s.push(r); s.pc = a; return
        if op == 0x40: s.setp(s.pull()); s.pc = s.pull() | s.pull() << 8; return
        if op == 0x60: s.pc = (s.pull() | s.pull() << 8) + 1; return
        if op == 0x4C: s.pc = s.f16(); return
        if op == 0x6C:
            a = s.f16(); s.pc = s.m[a] | s.m[(a & 0xFF00) | ((a + 1) & 0xFF)] << 8; return
        if op & 0x1F == 0x10:
            cond = [s.n == 0, s.n == 1, s.v == 0, s.v == 1, s.c == 0, s.c == 1, s.z == 0, s.z == 1][op >> 5]
            s.br(cond); return
        impl = {0x08: lambda: s.push(s.p(1)), 0x28: lambda: s.setp(s.pull()), 0x48: lambda: s.push(s.a),
                0x68: lambda: setattr(s, 'a', s.nz(s.pull())), 0x88: lambda: setattr(s, 'y', s.nz(s.y - 1)),
                0xA8: lambda: setattr(s, 'y', s.nz(s.a)), 0xC8: lambda: setattr(s, 'y', s.nz(s.y + 1)),
                0xE8: lambda: setattr(s, 'x', s.nz(s.x + 1)), 0x18: lambda: setattr(s, 'c', 0),
                0x38: lambda: setattr(s, 'c', 1), 0x58: lambda: setattr(s, 'i', 0), 0x78: lambda: setattr(s, 'i', 1),
                0xB8: lambda: setattr(s, 'v', 0), 0xD8: lambda: setattr(s, 'd', 0), 0xF8: lambda: setattr(s, 'd', 1),
                0x8A: lambda: setattr(s, 'a', s.nz(s.x)), 0x98: lambda: setattr(s, 'a', s.nz(s.y)),
                0xAA: lambda: setattr(s, 'x', s.nz(s.a)), 0xBA: lambda: setattr(s, 'x', s.nz(s.sp)),
                0x9A: lambda: setattr(s, 'sp', s.x), 0xCA: lambda: setattr(s, 'x', s.nz(s.x - 1)),
                0xEA: lambda: None, 0xB8 + 0: lambda: setattr(s, 'v', 0), 0x8A + 0: lambda: setattr(s, 'a', s.nz(s.x)),
                0x98 + 0: lambda: setattr(s, 'a', s.nz(s.y)), 0xBA + 0: lambda: setattr(s, 'x', s.nz(s.sp))}
        if op in impl: impl[op](); return
        if cc == 1:
            mode = ['inx', 'zp', 'imm', 'abs', 'iny', 'zpx', 'aby', 'abx'][bbb]
            if aaa == 4:
                if bbb == 2: raise RuntimeError('illegal %02X' % op)
                s.wr(ea(mode), s.a); return
            if mode == 'imm': v = s.f8()
            else: v = s.rd(ea(mode))
            if aaa == 0: s.a = s.nz(s.a | v)
            elif aaa == 1: s.a = s.nz(s.a & v)
            elif aaa == 2: s.a = s.nz(s.a ^ v)
            elif aaa == 3: s.adc(v)
            elif aaa == 5: s.a = s.nz(v)
            elif aaa == 6: s.cmp(s.a, v)
            elif aaa == 7: s.sbc(v)
            return
        if cc == 2:
            mode = ['imm', 'zp', 'acc', 'abs', None, 'zpx', None, 'abx'][bbb]
            if aaa in (4, 5) and mode in ('zpx', 'abx'): mode = 'zpy' if mode == 'zpx' else 'aby'
            if aaa in (4, 5) and bbb == 7 and aaa == 5: mode = 'aby'
            if mode == 'acc':
                a = s.a
                s.a = s.shift(aaa, a); return
            if aaa == 4: s.wr(ea(mode), s.x); return
            if aaa == 5:
                v = s.f8() if mode == 'imm' else s.rd(ea(mode)); s.x = s.nz(v); return
            a = ea(mode); v = s.rd(a)
            if aaa == 6: r = s.nz(v - 1)
            elif aaa == 7: r = s.nz(v + 1)
            else: r = s.shift(aaa, v)
            s.wr(a, r); return
        if cc == 0:
            mode = ['imm', 'zp', None, 'abs', None, 'zpx', None, 'abx'][bbb]
            if aaa == 1:
                v = s.rd(ea(mode)); s.z = int((s.a & v) == 0); s.n = v >> 7; s.v = v >> 6 & 1; return
            if aaa == 4: s.wr(ea(mode), s.y); return
            if aaa == 5: v = s.f8() if mode == 'imm' else s.rd(ea(mode)); s.y = s.nz(v); return
            if aaa == 6: v = s.f8() if mode == 'imm' else s.rd(ea(mode)); s.cmp(s.y, v); return
            if aaa == 7: v = s.f8() if mode == 'imm' else s.rd(ea(mode)); s.cmp(s.x, v); return
        raise RuntimeError('illegal opcode %02X at %04X' % (op, s.pc - 1))
    def shift(s, k, v):
        if k == 0: s.c = v >> 7; return s.nz(v << 1)
        if k == 1: c = s.c; s.c = v >> 7; return s.nz(v << 1 | c)
        if k == 2: s.c = v & 1; return s.nz(v >> 1)
        if k == 3: c = s.c; s.c = v & 1; return s.nz(v >> 1 | c << 7)
        raise RuntimeError('bad shift')
    def call(s, addr, a=0, maxcyc=200000):
        s.a = a; s.x = s.y = 0
        s.push(0xFF); s.push(0xFE)  # Return nach $FFFF
        s.pc = addr; n = 0
        while s.pc != 0xFFFF:
            s.step(); n += 1
            if n > maxcyc: raise RuntimeError('call overrun')

def load(path):
    d = open(path, 'rb').read()
    magic, ver, off, load_a, init, play, songs, start, speed = struct.unpack('>4sHHHHHHHI', d[:22])
    body = d[off:]
    if load_a == 0: load_a = body[0] | body[1] << 8; body = body[2:]
    mem = bytearray(65536); mem[load_a:load_a + len(body)] = body
    return mem, init, play, songs, start

def run(path, song=None, frames=500):
    mem, init, play, songs, start = load(path)
    trace = []
    cpu = CPU(mem, lambda r, v: trace.append((r, v)))
    mem[0xFFFF] = 0x60
    cpu.call(init, (song if song is not None else start) - 1)
    h = 2166136261; per = []
    for f in range(frames):
        trace.clear()
        cpu.call(play)
        per.append(len(trace))
        for r, v in trace: h = ((h ^ (r << 8 | v)) * 16777619) & 0xFFFFFFFF
    return h, per

if __name__ == '__main__':
    p = sys.argv[1]; song = int(sys.argv[2]) if len(sys.argv) > 2 else None
    fr = int(sys.argv[3]) if len(sys.argv) > 3 else 500
    h, per = run(p, song, fr)
    print('%s song=%s frames=%d sid-writes=%d hash=%08X' % (p, song, fr, sum(per), h))


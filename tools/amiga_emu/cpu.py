"""
cpu.py - Minimaler 68000-CPU-Kern fuer das STRUDELFORCE-Headless-Test-Harness.

Ziel: Ausfuehrung des Amiga-Bare-Metal-Programms (amiga/out/a.exe bzw. a.elf)
plus ThePlayer-6.1a-Replayer, deterministisch, mit Guru-Erkennung.

Scope (bewusst knapp, siehe README.md im selben Ordner):
  - 68000-Kernbefehle wie sie gcc -O2 -m68000 + Replayer-Asm erzeugen:
    MOVE-Familie, Arithmetik, Logik, Shifts, BitOps (BCHG/BSET/BCLR/BTST),
    Bcc/DBcc, JMP/JSR/RTS/RTE, MULU/MULS/DIVU/DIVS, MOVEM, MOVEP, TRAP.
  - KEINE indizierten EA (Xn) im Ziel-Programm (objdump-Census: 0 Vorkommen);
    Begegnung => TrapHalt('indexed').
  - Kein FPU (Projektregel: Null Floats), keine 68010+-Pfade (AttnFlags=0).

Entwurf:
  - Register als Listen; CCR im Low-Byte von self.sr (X=0x10 N=0x08 Z=0x04
    V=0x02 C=0x01).
  - Speicher via self.mem (machine.py): read/read8/read16/read32/write...
  - Illegalitaet/Adressfehler => TrapHalt (Harness meldet PC + Zustand).

Lizenz: MIT (Clean Room) - Teil des STRUDELFORCE-Test-Toolings.
"""

_X = 0x10
_N = 0x08
_Z = 0x04
_V = 0x02
_C = 0x01


class TrapHalt(Exception):
    """Fataler CPU-Stopp (Guru-Aequivalent).

    kind: 'illegal' | 'addr' | 'zero-div' | 'trapv' | 'chk' | 'priv' |
          'trap<n>' | 'stop' | 'reset' | 'indexed' | 'halt'
    """

    def __init__(self, kind, pc, detail=""):
        Exception.__init__(self, "%s @ PC=%08X %s" % (kind, pc, detail))
        self.kind = kind
        self.pc = pc
        self.detail = detail


class CPU(object):
    def __init__(self, mem):
        self.mem = mem
        self.d = [0] * 8
        self.a = [0] * 7
        self.pc = 0
        self.sr = 0x2700          # Supervisor, Interrupts maskiert
        self.insts = 0            # ausgefuehrte Instruktionen
        self.cycles = 0           # geschaetzte 68k-Takte (Beam-Modell)
        self.trace = []           # Trace-Ring: letzte N (pc, opcode)
        self.trace_max = 512
        self.stop_requested = False
        self.mnemonics = {}       # Mnemonic-Zaehler (objdump-Abgleich)

    # ------------------------------------------------------------------
    # Fetch-Helfer
    # ------------------------------------------------------------------
    def f8(self):
        v = self.mem.read8(self.pc)
        self.pc = (self.pc + 1) & 0xFFFFFF
        return v

    def f16(self):
        v = self.mem.read16(self.pc)
        self.pc = (self.pc + 2) & 0xFFFFFF
        return v

    def f32(self):
        v = self.mem.read32(self.pc)
        self.pc = (self.pc + 4) & 0xFFFFFF
        return v

    # ------------------------------------------------------------------
    # CCR-Helfer
    # ------------------------------------------------------------------
    def ccr(self):
        return self.sr & 0xFF

    def set_ccr(self, v):
        self.sr = (self.sr & 0xFF00) | (v & 0xFF)

    def _mask(self, v, size):
        return v & ((1 << (8 * size)) - 1)

    def _nz(self, v, size):
        """N/Z-Flags fuer Ergebnis v (size in Bytes: 1/2/4)."""
        cc = 0
        if size == 1:
            v &= 0xFF
            if v & 0x80:
                cc |= _N
        elif size == 2:
            v &= 0xFFFF
            if v & 0x8000:
                cc |= _N
        else:
            v &= 0xFFFFFFFF
            if v & 0x80000000:
                cc |= _N
        if (v & ((1 << (8 * size)) - 1)) == 0:
            cc |= _Z
        return cc

    def _logic_cc(self, v, size):
        """Logik-Ops: C=0, V=0, N/Z nach Ergebnis."""
        return self._nz(v, size)

    def _sign(self, v, size):
        if size == 1:
            return v - 0x100 if (v & 0x80) else v
        if size == 2:
            return v - 0x10000 if (v & 0x8000) else v
        return v - 0x100000000 if (v & 0x80000000) else v

    # ------------------------------------------------------------------
    # Effective Address
    # ------------------------------------------------------------------
    # Rueckgabe: (m, r, addr)
    #   m=0 Dn (r=Regnr)      m=1 An               m=2 (An)
    #   m=3 (An)+ [Caller post-inkrementiert!]     m=4 -(An) [bereits -size]
    #   m=5 d(An)             m=6 absolut          m=7 PC-relativ
    #   m=8 Immediate (addr=Rohwert, Vorzeichen je nach Instruktion)
    def ea(self, spec, size):
        m = (spec >> 3) & 7
        r = spec & 7
        if m == 0:
            return (0, r, 0)
        if m == 1:
            return (1, r, 0)
        if m == 2:
            return (2, r, self.mem.read32(self.a[r]) & 0xFFFFFFFF)
        if m == 3:
            return (3, r, self.mem.read32(self.a[r]) & 0xFFFFFFFF)
        if m == 4:
            na = (self.a[r] - size) & 0xFFFFFFFF
            self.a[r] = na
            return (4, r, na)
        if m == 5:
            if r == 1:
                d8 = self.f8()
                ext = self.f16()
                raise TrapHalt('indexed', self.pc - 2,
                               "(d8,An,Xn) ext=%04X d8=%d" % (ext, d8))
            d16 = self.f16()
            if d16 & 0x8000:
                d16 -= 0x10000
            return (5, r, (self.mem.read32(self.a[r]) + d16) & 0xFFFFFFFF)
        if m == 6:
            return (6, 0, self.f16())
        if r == 0:
            d16 = self.f16()
            if d16 & 0x8000:
                d16 -= 0x10000
            return (7, 0, (self.pc + d16) & 0xFFFFFFFF)
        if r == 1:
            d8 = self.f8()
            ext = self.f16()
            raise TrapHalt('indexed', self.pc - 2, "(d8,PC,Xn) ext=%04X" % ext)
        if r == 4:
            return (6, 0, self.f16())
        if r == 5:
            return (6, 0, self.f32())
        if r == 7:
            if size == 1:
                return (8, 0, self.f8())
            if size == 2:
                return (8, 0, self.f16())
            return (8, 0, self.f32())
        raise TrapHalt('illegal', self.pc - 2, "EA spec=%02X" % spec)

    # ------------------------------------------------------------------
    # Lese-/Schreib-Helfer (EA-basiert, fuer move/movea)
    # ------------------------------------------------------------------
    def read_ea(self, m, r, addr, size):
        if m == 0:
            v = self.d[r]
        elif m == 1:
            v = self.a[r]
        elif m in (2, 3, 4, 5, 6, 7):
            v = self.mem.read(addr, size)
            if m == 3:
                self.a[r] = (addr + size) & 0xFFFFFFFF
        elif m == 8:
            v = addr
        else:
            raise TrapHalt('illegal', self.pc - 2, "read EA m=%d" % m)
        return v & ((1 << (8 * size)) - 1)

    def write_ea(self, m, r, addr, size, val):
        val &= (1 << (8 * size)) - 1
        if m == 0:
            self.d[r] = val
        elif m == 1:
            self.a[r] = val
        elif m in (2, 3, 4, 5, 6, 7):
            self.mem.write(addr, size, val)
        else:
            raise TrapHalt('illegal', self.pc - 2, "write EA m=%d" % m)

    def regval(self, m, r, size):
        """Wert fuer Register-Quell-Operanden (m=0/1)."""
        if m == 0:
            v = self.d[r]
            if size == 1:
                v &= 0xFF
            elif size == 2:
                v &= 0xFFFF
            return v
        if m == 1:
            return self.a[r] & ((1 << (8 * size)) - 1)
        raise TrapHalt('illegal', self.pc - 2, "regval m=%d" % m)

    # ------------------------------------------------------------------
    # Arithmetik-Helfer (add/sub inkl. vollstaendiger CCR-Logik)
    # ------------------------------------------------------------------
    def _arith_cc(self, a, b, res, size, is_sub):
        """Vollstaendige CCR-Flags fuer ADD/SUB/NEG/CMP (res bereits voll)."""
        msk = (1 << (8 * size)) - 1
        a &= msk
        b &= msk
        res &= msk
        cc = 0
        if is_sub:
            carry = 1 if (a - b) < 0 else 0
        else:
            carry = 1 if (a + b) > msk else 0
        if carry:
            cc |= _C
        sa = self._sign(a, size)
        sb = self._sign(b, size)
        sr = self._sign(res, size)
        if is_sub:
            sb = -sb
        if sa == sb:
            if (sa ^ sr) & (1 << (8 * size - 1)):
                cc |= _V
        elif not is_sub:
            if (sa ^ sr) & (1 << (8 * size - 1)):
                cc |= _V
        cc |= self._nz(res, size)
        return res, cc

    def _shift_do(self, op, cnt, src, size):
        """op: 0=LSL/ASL, 2=LSR, 4=ASR. Rueckgabe (res, cc)."""
        msk = (1 << (8 * size)) - 1
        bits = size * 8
        src &= msk
        if cnt == 0:
            return src, 0
        if cnt >= bits:
            res = 0
            cc = _C
        else:
            if op == 0:                     # LSL/ASL
                res = (src << cnt) & msk
                cc = _C if (src >> (bits - cnt)) & 1 else 0
            elif op == 2:                   # LSR
                res = src >> cnt
                cc = _C if (src >> (cnt - 1)) & 1 else 0
            else:                           # ASR
                sign = 1 if (src >> (bits - 1)) & 1 else 0
                fill = ((1 << cnt) - 1) << (bits - cnt)
                res = ((src >> cnt) | (msk if sign else 0) & fill) & msk
                cc = _C if sign else 0
                # V-Flag: nur ASR definiert (WR = letztes Ausgabe-Bit xor C)
                out_msb = (res >> (bits - 1)) & 1
                if out_msb ^ cc:
                    cc |= _V
        return res & msk, cc
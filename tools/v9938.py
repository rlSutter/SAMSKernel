#!/usr/bin/env python3
"""v9938.py - a model of the Yamaha V9938 for the simulator (sim9900.Machine with
v9938=True), and a renderer for what it shows.

As the TI's V9938 cards wire it (the EVPC, the Geneve, the Mechatronic 80-column
card; the MODE0 and MODE1 lines are CPU address bits >0002 and >0004):
    write >8C00 port #0  VRAM data            read >8800 port #0  VRAM data
    write >8C02 port #1  address / register   read >8802 port #1  status register
    write >8C04 port #2  palette data
    write >8C06 port #3  register, indirect (R#17)

What is modelled (the Technical Data Book, Yamaha, August 1985; the programmer's
guide, the reference where the two differ):
  - 128K of VRAM, 17-bit addresses (R#14 holds A16-A14); the address counter
    carries into R#14 in Graphic 4-7 and wraps inside the 16K block otherwise;
  - registers R#0-R#23 and R#32-R#46 (writes elsewhere are kept and do nothing);
  - status registers S#0-S#9 through R#15 (S#1's ID: 0, a V9938; S#2's TR set, VR
    in the first 70 of a frame's 262 lines by the instruction clock, CE while a
    command waits for data from the CPU);
  - the palette, 16 entries of 9 bits, through R#16 and port #2;
  - the command engine in Graphic 4-7: HMMC YMMM HMMM HMMV LMMC LMCM LMMM LMMV
    LINE SRCH PSET POINT STOP and the logical operations (IMP AND OR EOR NOT and
    their T forms).  A command completes at once, except LMMC and HMMC, which
    take their bytes through R#44 as the CPU writes them;
  - a render of Graphic 4 (256 x 192 or 212, 4 bits a pixel, the display page of
    R#2, the vertical offset of R#23, color 0 by the TP bit) with sprite mode 2
    (16 bytes of colors a sprite, 8 a line, CC and EC); text modes are read as
    text by sim9900.screen.
Not modelled: timing (a command takes no time), the 64K expansion RAM, interlace
and the even/odd pages, Graphic 5-7 rendering, the light pen and the mouse.
"""
import numpy as np

VBL_FRAME = 3000          # the simulator's instructions a frame (sim9900.VSYNC_INSNS)

# commands: R#46's high nibble
STOP, POINT, PSET, SRCH, LINE, LMMV, LMMM, LMCM, LMMC, HMMV, HMMM, YMMM, HMMC = (
    0x0, 0x4, 0x5, 0x6, 0x7, 0x8, 0x9, 0xA, 0xB, 0xC, 0xD, 0xE, 0xF)


def screen_mode(v):
    """The display mode from R#0 and R#1: 'T1' 'T2' 'G1' 'G2' 'G3' 'MC' 'G4' 'G5' 'G6' 'G7'."""
    m = ((v[1] >> 4) & 1, (v[1] >> 3) & 1, (v[0] >> 1) & 1, (v[0] >> 2) & 1, (v[0] >> 3) & 1)
    m1, m2, m3, m4, m5 = m
    if m1:
        return 'T2' if m4 else 'T1'
    if m2:
        return 'MC'
    k = (m5 << 2) | (m4 << 1) | m3
    return {0: 'G1', 1: 'G2', 2: 'G3', 3: 'G4', 5: 'G5', 6: 'G6', 7: 'G7'}.get(k, 'G1')


# pixels a byte and the screen's width, by mode (the command engine's geometry)
GEOM = {'G4': (2, 256), 'G5': (4, 512), 'G6': (2, 512), 'G7': (1, 256)}


class V9938:
    def __init__(self, m):
        self.m = m
        m.vram = bytearray(0x20000)
        self.pal = [0] * 16                 # 9-bit: R << 6 | G << 3 | B
        # the power-up palette of the MSX2 BIOS (the chip's own is undefined)
        for i, rgb in enumerate((0x000, 0x000, 0x161, 0x373, 0x117, 0x227, 0x511, 0x637,
                                 0x711, 0x733, 0x661, 0x664, 0x141, 0x625, 0x555, 0x777)):
            r, b, g = (rgb >> 8) & 7, (rgb >> 4) & 7, rgb & 7       # (stored as 0RB0G: R, B, G)
            self.pal[i] = (r << 6) | (g << 3) | b
        self.pal_latch = None
        self.pal_writes = []                # (index, 9-bit value), in order (the tests read them)
        self.ce = False                     # a command is waiting for the CPU's bytes
        self.cmd = None                     # its state
        self.status_color = 0               # S#7
        self.commands = []                  # (command, op, sx, sy, dx, dy, nx, ny, clr, arg): what was run
        self.bad_regs = []                  # writes to registers that do not exist (24-31, 47-63)

    # ---- ports ---------------------------------------------------------
    def mode(self):
        return screen_mode(self.m.vregs)

    def inc_addr(self):
        m = self.m
        if self.mode() in GEOM:
            m.vaddr = (m.vaddr + 1) & 0x1FFFF
            m.vregs[14] = m.vaddr >> 14
        else:
            m.vaddr = (m.vaddr & 0x1C000) | ((m.vaddr + 1) & 0x3FFF)

    def read_data(self):
        m = self.m
        v = m.vram[m.vaddr]
        self.inc_addr()
        m.vlatch = None
        return v

    def write_data(self, val):
        m = self.m
        m.vram[m.vaddr] = val
        m.vwcount = getattr(m, 'vwcount', 0) + 1
        self.inc_addr()
        m.vlatch = None

    def read_status(self):
        m = self.m
        m.vlatch = None
        s = m.vregs[15] & 0x0F
        if s == 0:
            v = m.vstatus
            m.vstatus = 0
            return v
        if s == 1:
            return 0x00                     # ID 0 (bits 5-1): a V9938; no light pen, no line interrupt
        if s == 2:
            # TR, VR (vertical blanking: the first 70 of a frame's 262 lines, after the frame
            # interrupt, by the simulator's instruction clock), the two bits always set, CE
            vr = 0x40 if (m.insns % VBL_FRAME) < VBL_FRAME * 70 // 262 else 0
            return 0x80 | vr | 0x0C | (0x01 if self.ce else 0)
        if s == 7:
            return self.status_color
        return 0

    def write_ctrl(self, val):
        m = self.m
        if m.vlatch is None:
            m.vlatch = val
            return
        lo, hi = m.vlatch, val
        m.vlatch = None
        if hi & 0x80:
            self.write_reg(hi & 0x3F, lo)
        else:
            m.vaddr = ((m.vregs[14] & 7) << 14) | ((hi & 0x3F) << 8) | lo

    def write_reg(self, reg, val):
        m = self.m
        if 24 <= reg <= 31 or reg > 46:
            self.bad_regs.append((reg, val))
            return
        m.vregs[reg] = val
        m.__dict__.setdefault('regwrites', []).append((reg, val))
        if reg == 1:
            m.__dict__.setdefault('vr1_writes', []).append((m.vregs[0], val))
        if reg == 16:
            self.pal_latch = None
        if reg == 44 and self.ce:
            self.feed(val)
        if reg == 46:
            self.start(val)

    def write_palette(self, val):
        m = self.m
        if self.pal_latch is None:
            self.pal_latch = val
            return
        rb, g = self.pal_latch, val
        self.pal_latch = None
        i = m.vregs[16] & 15
        v = (((rb >> 4) & 7) << 6) | ((g & 7) << 3) | (rb & 7)
        self.pal[i] = v
        self.pal_writes.append((i, v))
        m.vregs[16] = (i + 1) & 15

    def write_indirect(self, val):
        m = self.m
        r17 = m.vregs[17]
        reg = r17 & 0x3F
        if reg != 17:
            self.write_reg(reg, val)
        if not r17 & 0x80:
            m.vregs[17] = (r17 & 0xC0) | ((reg + 1) & 0x3F)

    # ---- the command engine ------------------------------------------
    def regs(self):
        v = self.m.vregs
        sx = v[32] | ((v[33] & 1) << 8)
        sy = v[34] | ((v[35] & 3) << 8)
        dx = v[36] | ((v[37] & 1) << 8)
        dy = v[38] | ((v[39] & 3) << 8)
        nx = v[40] | ((v[41] & 1) << 8)
        ny = v[42] | ((v[43] & 3) << 8)
        return sx, sy, dx, dy, nx, ny, v[44], v[45]

    def addr(self, x, y):
        ppb, w = GEOM[self.mode()]
        if self.mode() == 'G6':
            pass
        return ((y & 1023) * (w // ppb) + (x % w) // ppb) & 0x1FFFF

    def getpix(self, x, y):
        ppb, w = GEOM[self.mode()]
        b = self.m.vram[self.addr(x, y)]
        bits = 8 // ppb
        k = ppb - 1 - (x % ppb)
        return (b >> (k * bits)) & ((1 << bits) - 1)

    def setpix(self, x, y, c, op):
        ppb, w = GEOM[self.mode()]
        bits = 8 // ppb
        mask = (1 << bits) - 1
        c &= mask
        if op & 8 and c == 0:
            return                          # the T operations leave colour 0 out
        a = self.addr(x, y)
        k = ppb - 1 - (x % ppb)
        old = (self.m.vram[a] >> (k * bits)) & mask
        new = [c, old & c, old | c, old ^ c, (~c) & mask][op & 7] if (op & 7) <= 4 else c
        self.m.vram[a] = (self.m.vram[a] & ~(mask << (k * bits)) & 0xFF) | (new << (k * bits))

    def start(self, val):
        cmd, op = val >> 4, val & 15
        mode = self.mode()
        sx, sy, dx, dy, nx, ny, clr, arg = self.regs()
        self.commands.append((cmd, op, sx, sy, dx, dy, nx, ny, clr, arg))
        self.ce = False
        self.cmd = None
        if cmd == STOP or mode not in GEOM:
            return
        ppb, w = GEOM[mode]
        nx = nx or 512
        ny = ny or 1024
        dix = -1 if arg & 4 else 1
        diy = -1 if arg & 8 else 1
        vram = self.m.vram
        if cmd in (HMMV, HMMM, YMMM, HMMC):
            # byte commands: x is in dots, rounded down to a byte
            bpr = w // ppb
            def ba(x, y): return ((y & 1023) * bpr + ((x % w) // ppb)) & 0x1FFFF
            nb = max(1, nx // ppb)
            if cmd == HMMV:
                for j in range(ny):
                    for i in range(nb):
                        vram[ba(dx + dix * i * ppb, dy + diy * j)] = clr
            elif cmd == HMMM:
                rows = []
                for j in range(ny):
                    rows.append([vram[ba(sx + dix * i * ppb, sy + diy * j)] for i in range(nb)])
                for j in range(ny):
                    for i in range(nb):
                        vram[ba(dx + dix * i * ppb, dy + diy * j)] = rows[j][i]
            elif cmd == YMMM:
                # from DX (x) to the edge in DIX's direction, rows SY -> DY
                xs = list(range(dx, w, ppb)) if dix > 0 else list(range(dx, -1, -ppb))
                rows = [[vram[ba(x, sy + diy * j)] for x in xs] for j in range(ny)]
                for j in range(ny):
                    for k, x in enumerate(xs):
                        vram[ba(x, dy + diy * j)] = rows[j][k]
            elif cmd == HMMC:
                self.cmd = {'kind': 'H', 'x0': dx, 'y': dy, 'i': 0, 'j': 0, 'nb': nb, 'ny': ny,
                            'dix': dix, 'diy': diy, 'ppb': ppb, 'ba': ba}
                self.ce = True
                self.feed(clr)
            return
        if cmd == LMMV:
            for j in range(ny):
                for i in range(nx):
                    self.setpix(dx + dix * i, dy + diy * j, clr, op)
        elif cmd == LMMM:
            src = [[self.getpix(sx + dix * i, sy + diy * j) for i in range(nx)] for j in range(ny)]
            for j in range(ny):
                for i in range(nx):
                    self.setpix(dx + dix * i, dy + diy * j, src[j][i], op)
        elif cmd == LMCM:
            self.status_color = self.getpix(sx, sy)
        elif cmd == LMMC:
            self.cmd = {'kind': 'L', 'x0': dx, 'y': dy, 'i': 0, 'j': 0, 'nx': nx, 'ny': ny,
                        'dix': dix, 'diy': diy, 'op': op}
            self.ce = True
            self.feed(clr)
        elif cmd == PSET:
            self.setpix(dx, dy, clr, op)
        elif cmd == POINT:
            self.status_color = self.getpix(sx, sy)
        elif cmd == LINE:
            # NX: the long side's dots, NY: the short side's; MAJ (bit 0) = 1: the long side is y
            maj = arg & 1
            x, y, e = dx, dy, 0
            for k in range(nx + 1):
                self.setpix(x, y, clr, op)
                if maj:
                    y += diy
                else:
                    x += dix
                e += ny
                if 2 * e >= nx and nx:
                    e -= nx
                    if maj:
                        x += dix
                    else:
                        y += diy
        elif cmd == SRCH:
            eq = arg & 2
            x = sx
            while 0 <= x < w:
                c = self.getpix(x, sy)
                if (c == (clr & ((1 << (8 // ppb)) - 1))) == bool(eq):
                    break
                x += dix

    def feed(self, val):
        c = self.cmd
        if c is None:
            self.ce = False
            return
        if c['kind'] == 'H':
            a = c['ba'](c['x0'] + c['dix'] * c['i'] * c['ppb'], c['y'] + c['diy'] * c['j'])
            self.m.vram[a] = val
            c['i'] += 1
            if c['i'] == c['nb']:
                c['i'] = 0
                c['j'] += 1
        else:
            self.setpix(c['x0'] + c['dix'] * c['i'], c['y'] + c['diy'] * c['j'], val, c['op'])
            c['i'] += 1
            if c['i'] == c['nx']:
                c['i'] = 0
                c['j'] += 1
        if c['j'] >= c['ny']:
            self.cmd = None
            self.ce = False

    # ---- the picture ---------------------------------------------------
    def rgb(self, i):
        v = self.pal[i & 15]
        return ((v >> 6) & 7) * 255 // 7, ((v >> 3) & 7) * 255 // 7, (v & 7) * 255 // 7


def palette_rgb(m):
    return [m.v99.rgb(i) for i in range(16)]


def render(m):
    """What a V9938 in Graphic 4 shows: a numpy array (lines, 256, 3).  Other modes:
    a blank of the backdrop colour (read text modes with sim9900.screen)."""
    v, vram, d = m.vregs, m.vram, m.v99
    lines = 212 if v[9] & 0x80 else 192
    pal = np.array([d.rgb(i) for i in range(16)], dtype=np.uint8)
    back = v[7] & 15
    img = np.zeros((lines, 256, 3), dtype=np.uint8)
    img[:, :] = pal[back]
    if not v[1] & 0x40 or screen_mode(v) != 'G4':
        return img
    page = ((v[2] >> 5) & 3) * 0x8000
    tp = bool(v[8] & 0x20)
    idx = np.zeros((lines, 256), dtype=np.uint8)
    for y in range(lines):
        row = (y + v[23]) & 255
        a = page + row * 128
        b = np.frombuffer(bytes(vram[a:a + 128]), dtype=np.uint8)
        idx[y, 0::2] = b >> 4
        idx[y, 1::2] = b & 15
    cols = pal[idx]
    if not tp:
        cols[idx == 0] = pal[back]
    img[:] = cols
    if not v[8] & 0x02:
        sprites(m, img, pal, lines)
    return img


def sprite_tables(m):
    v = m.vregs
    # mode 2: A8 and A7 come out 0 (R#5 AND >FC), as on the chip, MAME and js99er
    sat = (((v[11] & 3) << 15) | ((v[5] & 0xFC) << 7)) & 0x1FFFF
    return sat, sat - 0x200, (v[6] & 0x3F) << 11


def sprites(m, img, pal, lines):
    v, vram = m.vregs, m.vram
    sat, sct, spt = sprite_tables(m)
    size = 16 if v[1] & 2 else 8
    mag = 2 if v[1] & 1 else 1
    n = 0
    spr = []
    for s in range(32):
        y = vram[sat + 4 * s]
        if y == 216:
            break
        spr.append((s, y, vram[sat + 4 * s + 1], vram[sat + 4 * s + 2]))
    for line in range(lines):
        on = []
        for s, y, x, p in spr:
            top = (y + 1 - v[23]) & 255
            r = (line - top) & 255
            if r < size * mag:
                on.append((s, r // mag, x, p))
                if len(on) == 8:
                    break
        drawn = {}                           # x -> (colour, priority sprite)
        last_nocc = None
        for s, r, x, p in on:
            cbyte = vram[sct + 16 * s + r]
            ec, cc, col = cbyte & 0x80, cbyte & 0x40, cbyte & 15
            if size == 16:
                p &= 0xFC
            bits = (vram[spt + 8 * p + r] << 8)
            if size == 16:
                bits |= vram[spt + 8 * p + 16 + r]
            x0 = x - (32 if ec else 0)
            if cc and last_nocc is None:
                continue
            if not cc:
                last_nocc = s
            for k in range(size * mag):
                if bits & (0x8000 >> (k // mag)):
                    xx = x0 + k
                    if not 0 <= xx < 256:
                        continue
                    if cc:
                        if xx in drawn and drawn[xx][1] == last_nocc:
                            drawn[xx] = (drawn[xx][0] | col, last_nocc)
                    elif xx not in drawn:
                        drawn[xx] = (col, s)
        for xx, (c, _) in drawn.items():
            if c:
                img[line, xx] = pal[c]


def save(m, path, scale=2):
    from PIL import Image
    img = render(m)
    Image.fromarray(img).resize((256 * scale, img.shape[0] * scale), Image.NEAREST).save(path)

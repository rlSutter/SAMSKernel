#!/usr/bin/env python3
"""A port of js99er's "Generic" floppy disk controller (src/app/emulator/classes/generic-fdc.ts in
https://github.com/Rasmus-M/js99er-angular), for the simulator: what a program sees when the owner picks
"Generic" in js99er's Floppy disk setting.

It is not a controller at all.  Its card is a 160-byte ROM at >4000 whose DSR routines are all INCT R11 / B *R11
(a plain "handled" return) and whose real work is done by the emulator: when the CPU is about to execute an
instruction at one of those entry points (>406E power-up, >4070 DSK1, >4074 DSK2, >4078 DSK3, >407C DSK,
>4080 FILES, >4084-409C the subprograms >10-16) with the card on, the emulator reads the PAB straight out of VRAM
(its address is >8356 less 14: it ignores >8354), does the operation on its in-memory model of the disk and
writes the answer into VRAM.  Ported here, the parts a kernel program uses: the power-up (CALL FILES(3): the
buffer header at >37D8 and >8370 = >37D7, and nothing else in VRAM is touched), DSK1 LOAD, STATUS and an
error for the rest, and subprogram >16.  Differences from TI's controller worth knowing, all from that source:
  - the card's ROM is 160 bytes: the rest of >4000->5FFF reads as zero;
  - LOAD copies min(PAB+6, the file's length) bytes and never checks PAB+6 against the length;
  - the power-up routine does not clear the buffer area, as TI's clears >828 bytes;
  - the PAB is found as >8356 - 14 (a three-letter device name 'DSK' uses - 13).
Used as m.tifdc, like tools/tifdc.TIFDC and tools/jsmyarc.JSMYARC (sim9900 calls hook() before each instruction at
the card's entry points).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tifdc

ROM = bytes([
    0xAA, 0x01, 0x00, 0x00, 0x40, 0x10, 0x00, 0x00, 0x40, 0x14, 0x40, 0x3A, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x40, 0x6E,
    0x40, 0x1E, 0x40, 0x70, 0x04, 0x44, 0x53, 0x4B, 0x31, 0x00,
    0x40, 0x28, 0x40, 0x74, 0x04, 0x44, 0x53, 0x4B, 0x32, 0x00,
    0x40, 0x32, 0x40, 0x78, 0x04, 0x44, 0x53, 0x4B, 0x33, 0x00,
    0x00, 0x00, 0x40, 0x7C, 0x03, 0x44, 0x53, 0x4B,
    0x40, 0x44, 0x40, 0x80, 0x05, 0x46, 0x49, 0x4C, 0x45, 0x53,
    0x40, 0x4A, 0x40, 0x84, 0x01, 0x10,
    0x40, 0x50, 0x40, 0x88, 0x01, 0x11,
    0x40, 0x56, 0x40, 0x8C, 0x01, 0x12,
    0x40, 0x5C, 0x40, 0x90, 0x01, 0x13,
    0x40, 0x62, 0x40, 0x94, 0x01, 0x14,
    0x40, 0x68, 0x40, 0x98, 0x01, 0x15,
    0x00, 0x00, 0x40, 0x9C, 0x01, 0x16,
    0x04, 0x5B] + [0x05, 0xCB, 0x04, 0x5B] * 12)
assert len(ROM) == 0xA0, hex(len(ROM))

FILE_ERROR, DEVICE_ERROR, ILLEGAL_OPERATION = 7, 6, 3


class JSGENERIC:
    cru_base, cru_bits = 0x880, 1                  # CRU >1100: bit 0 turns the ROM on, nothing else is decoded
    hook_lo, hook_hi = 0x406E, 0x409C

    def __init__(self, image=None):
        self.rom = ROM
        self.rom_on = False
        self.image = image if image is not None else bytearray(1440 * 256)
        self.loads = []                            # (name, bytes copied) for each LOAD: what the tests look at
        self.calls = []                            # the opcodes seen

    def cru_write(self, n, v):
        if n == 0:
            self.rom_on = bool(v)

    def cru_read(self, n):
        return self.rom_on if n == 0 else False

    def read(self, addr):
        a = addr - 0x4000
        return self.rom[a] if 0 <= a < len(self.rom) else 0

    def write(self, addr, val):
        pass

    # the emulator's hooks ------------------------------------------------------------------------
    def hook(self, m, cpu, pc):
        status = 0
        if pc == 0x406E:
            self.set_files(m, 3)
        elif pc in (0x4070, 0x4074, 0x4078):
            drive = {0x4070: 0, 0x4074: 1, 0x4078: 2}[pc]
            status = self.dsr(m, drive, m.rw(0x8356) - 14)
        elif pc == 0x407C:
            status = 0x20                          # DSK.diskname: not modelled
        elif pc == 0x4080:
            self.set_files(m, 3)
        elif pc == 0x409C:
            self.set_files(m, m.scratch[0x4C])
        m.scratch[0x7C] |= status

    def set_files(self, m, n):
        if n > 0:
            top = 0x3DEF - (256 + 256 + 6) * n - 5 - 1
            m.scratch[0x70] = (top >> 8) & 0xFF; m.scratch[0x71] = top & 0xFF
            for b in (0xAA, 0x3F, 0xFF, 0x11, n):
                top += 1
                m.vram[top & 0x3FFF] = b
        else:
            m.scratch[0x70] = 0x3F; m.scratch[0x71] = 0xFF

    def dsr(self, m, drive, pab):
        v = m.vram
        op = v[pab]
        flags = v[pab + 1]
        buf = (v[pab + 2] << 8) | v[pab + 3]
        count = (v[pab + 6] << 8) | v[pab + 7]
        nlen = v[pab + 9]
        name = bytes(v[pab + 10: pab + 10 + nlen]).decode('latin-1').strip()
        self.calls.append((op, name))
        if drive != 0:                             # one disk image here; DSK2 and DSK3 have none
            self.error(m, pab, DEVICE_ERROR)
            return 0
        if not name.startswith('DSK1.'):
            return 0x20
        fname = name[5:]
        err = 0
        if op == 5:                                # LOAD: copies min(PAB+6, the file's length), no length check
            data = tifdc.read_program(self.image, fname)
            if data is None:
                err = FILE_ERROR
            else:
                n = min(count, len(data))
                for i in range(n):
                    v[(buf + i) & 0x3FFF] = data[i]
                self.loads.append((fname, n))
        elif op == 9:                              # STATUS
            v[pab + 8] = 0 if tifdc.read_program(self.image, fname) is not None else 0x80
        else:
            err = ILLEGAL_OPERATION
        if err:
            self.error(m, pab, err)
        return 0

    def error(self, m, pab, code):
        m.vram[pab + 1] = (m.vram[pab + 1] | (code << 5)) & 0xFF

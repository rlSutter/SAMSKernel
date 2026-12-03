"""A MODEL of a serial mouse (the Microsoft protocol) on a TI RS232 card, for the simulator: lib/sermouse.a99's tests.

From F18PAINT's tests/mice.py (SerialMouse), made general: the card at CRU >1300 or >1500, the mouse on its 9902 #1 (+>40) or #2
(+>80).  It plugs into sim9900's card slot (Machine.tifdc: an object with cru_base, cru_bits, cru_read, cru_write, rom_on, read,
write), as the disk-controller models do; attach(m) also shows the VDP's interrupt line on the 9901's input 2.

What is modeled of the TMS9902 (as MAME's tms9902 model and Stuart Conner's driver have it, not the chip itself):
  bit 31 written 1   reset: /RTS inactive (the mouse loses its power), the receive buffer empty
  bit 16             /RTS: turning it on powers the mouse, which sends 'M' `m_delay` instructions later
  bit 21 (read)      a byte is in the receive buffer; bits 0-7 (read) are it; bit 18 written 0 takes it
  bit 11 (read)      a byte came while one was still there, and was lost (an overrun)
  writes to the other bits are logged (`log`, as (bit, value)), so a test can check the set-up (`loads()` gives the LDCRs).
`packets` is a list of (frame, dx, dy, left, right): each becomes the three bytes of a packet, 1,350 instructions (7.5 ms at
1200 baud) apart, from that frame's start.  `bytes_at` is a list of (instruction count, byte) sent as they are.  A byte sent
while the mouse has no power is not sent.  `answers` False: a port with nothing on it (no 'M').
"""

PERFRAME = 3000          # sim9900.VSYNC_INSNS


def packet(dx, dy, left, right):
    """The three bytes of a Microsoft-protocol packet."""
    dx &= 0xFF
    dy &= 0xFF
    b1 = 0x40 | (0x20 if left else 0) | (0x10 if right else 0) | ((dy >> 6) << 2) | (dx >> 6)
    return [b1, dx & 0x3F, dy & 0x3F]


class SerialMouse:
    cru_bits = 0x80                             # a card's 128 bits: >xx00-xxFF

    def __init__(self, packets=(), card=0x1300, port=1, m_delay=2000, answers=True, bytes_at=()):
        self.cru_base = card // 2
        self.uart = 0x20 * port                 # 9902 #1 at +>40 (bit +>20), #2 at +>80
        self.rom_on = False
        self.rom = bytearray(0x2000)
        self.rom[0] = 0xAA
        self.rts = False
        self.queue = []                         # (time, byte)
        self.rbr = None                         # the byte loaded, or None
        self.rover = False
        self.lost = 0
        self.log = []                           # (bit, value) of the mouse's 9902
        self.other_log = []                     # writes to the card's other 9902
        self.packets = list(packets)
        self.bytes_at = list(bytes_at)
        self.m_delay = m_delay
        self.answers = answers
        self.m = None
        self.rom_off_access = 0                 # 9902 bits touched with the card's ROM off

    def attach(self, m):
        self.m = m
        orig = m.cru_read

        def cru_read(bit):
            if bit == 2:
                return 0 if (m.vstatus & 0x80) and (m.vregs[1] & 0x20) else 1
            return orig(bit)
        m.cru_read = cru_read
        for f, dx, dy, l, r in self.packets:
            t = f * PERFRAME
            for i, b in enumerate(packet(dx, dy, l, r)):
                self.queue.append((t + i * 1350, b))
        self.queue += list(self.bytes_at)
        self.queue.sort()
        m.tifdc = self

    def send(self, dx, dy, left=False, right=False, delay=0, spacing=1350):
        """A packet sent from now (+ delay), its bytes `spacing` instructions apart (1,350 is 7.5 ms, 1200 baud)."""
        now = self.m.insns
        for i, b in enumerate(packet(dx, dy, left, right)):
            self.queue.append((now + delay + i * spacing, b))
        self.queue.sort()

    def sync(self):
        now = self.m.insns
        while self.queue and self.queue[0][0] <= now:
            t, b = self.queue.pop(0)
            if not self.rts:
                continue                        # no power: nothing sent
            if self.rbr is None:
                self.rbr = b
            else:
                self.rover = True
                self.lost += 1

    def _mine(self, n):
        return self.uart <= n < self.uart + 32

    def cru_write(self, n, v):
        if n == 0:
            self.rom_on = bool(v)
            return
        if not self._mine(n):
            if 0x20 <= n < 0x60:
                self.other_log.append((n, 1 if v else 0))
            return
        if not self.rom_on:
            self.rom_off_access += 1
        u = n - self.uart
        self.log.append((u, 1 if v else 0))
        self.sync()
        if u == 31 and v:
            self.rts = False
            self.rbr = None
            self.rover = False
        elif u == 16:
            if v and not self.rts and self.answers:
                self.queue.append((self.m.insns + self.m_delay, ord('M')))
                self.queue.sort()
            self.rts = bool(v)
        elif u == 18 and not v:
            self.rbr = None
            self.rover = False

    def cru_read(self, n):
        if not self._mine(n):
            return 0                            # the card's other 9902: nothing has come
        if not self.rom_on:
            self.rom_off_access += 1
        u = n - self.uart
        self.sync()
        if u == 21:
            return 1 if self.rbr is not None else 0
        if 0 <= u <= 7:
            return ((self.rbr or 0) >> u) & 1
        if u == 11:
            return 1 if self.rover else 0
        return 0

    def read(self, addr):
        return self.rom[addr - 0x4000]

    def write(self, addr, val):
        pass

    def loads(self):
        """The register loads, as (value, bits) runs of consecutive bit writes from bit 0 (LDCR)."""
        out, run = [], []
        for u, v in self.log:
            if run and u == run[-1][0] + 1:
                run.append((u, v))
            else:
                if run and run[0][0] == 0:
                    out.append((sum(b << i for i, (_, b) in enumerate(run)), len(run)))
                run = [(u, v)]
        if run and run[0][0] == 0:
            out.append((sum(b << i for i, (_, b) in enumerate(run)), len(run)))
        return out

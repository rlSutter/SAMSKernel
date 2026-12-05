"""A MODEL of the PicoPEB's PlayThing card and the Pico's side of its byte channel, for the simulator: lib/plaything.a99's tests.

From the HDX DSR's source (hdx232-p01.a99, F. G. Kaal; its ROM is the PicoPEB's plaything.ROM): with the card's ROM on, the
word at >5FFC is a flag and the byte at >5FFE the data.  To send, the TI puts the byte at >5FFE, writes >FFFF to >5FFC and waits
until the flag's high byte is 0 (the Pico has taken it).  To receive, it writes >FE00 to >5FFC and waits until the flag's high
byte is 0; the byte is then at >5FFE.  The HDX DSR gives up after a while and writes 0 to the flag.  This is a model of that
reading, not of the PicoPEB's firmware: what the Pico does when no byte has come in (the model leaves the flag alone, so the
TI waits) is read from the HDX DSR's time-out, not from the firmware.

cru_base    the card's CRU base (>1D00, as on the PicoPEB)
incoming    bytes the other end has sent (a bytearray; the TI takes them in order)
sent        the bytes the TI sent
delay       instructions between the TI's flag write and the Pico's answer
dead        the Pico never takes a byte (PLAYT=1: a card with no serial port or WiFi behind it)
header      the ROM's first byte is >AA (False: no ROM there)
Logged: `errors` (a data byte written while a request is up), `withdrawn` (flag writes of 0
while a request was up).
"""


class PlayThing:
    def __init__(self, cru_base=0x1D00, delay=30, dead=False, header=True):
        self.cru_base = cru_base
        self.delay = delay
        self.dead = dead
        self.header = header
        self.on = False
        self.m = None
        self.flag = 0
        self.byte = 0
        self.req = None              # ('send', due) or ('recv', due)
        self.incoming = bytearray()
        self.sent = bytearray()
        self.errors = []
        self.withdrawn = 0
        self.lost = bytearray()      # bytes sent while a request was withdrawn

    def attach(self, m):
        self.m = m
        m.cards.append(self)
        return self

    def cru_write(self, n, v):
        if n == 0:
            self.on = bool(v)

    def _sync(self):
        if self.req is None or self.dead:
            return
        kind, due = self.req
        if self.m.insns < due:
            return
        if kind == 'send':
            self.sent.append(self.byte)
        else:
            if not self.incoming:
                return               # nothing has come in: the flag stays up
            self.byte = self.incoming.pop(0)
        self.flag &= 0x00FF
        self.req = None

    def read(self, addr):
        if addr == 0x4000:
            return 0xAA if self.header else 0
        if 0x5FFC <= addr <= 0x5FFF:
            self._sync()
            if addr == 0x5FFC: return self.flag >> 8
            if addr == 0x5FFD: return self.flag & 0xFF
            if addr == 0x5FFE: return self.byte
            return 0
        return None

    def write(self, addr, val):
        if not 0x5FFC <= addr <= 0x5FFF:
            return False
        self._sync()
        if addr == 0x5FFE:
            if self.req is not None:
                self.errors.append('the data byte written while a request is up')
            self.byte = val
        elif addr == 0x5FFC:
            self.flag = (val << 8) | (self.flag & 0xFF)
            if val == 0xFF:
                self.req = ('send', self.m.insns + self.delay)
            elif val == 0xFE:
                self.req = ('recv', self.m.insns + self.delay)
            elif val == 0:
                if self.req is not None:
                    self.withdrawn += 1
                self.req = None
        elif addr == 0x5FFD:
            self.flag = (self.flag & 0xFF00) | val
        return True

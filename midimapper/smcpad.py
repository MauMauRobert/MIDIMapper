"""M-VAVE SMC-PAD configuration protocol (pad colours) over USB MIDI SysEx.

Protocol (reverse engineered from the official MidiSuite app, see
github.com/spectalive/smc-pad):

  logical packet = 00 59 <cmd> <len24-le> <data...> <checksum>
  checksum       = ~sum(data) & 0xFF
  wire           = F0 <logical bytes bit-packed LSB-first into 7-bit bytes> F7

  0x11  identity query            (data empty)
  0x23  flash read   data = <region> <addr32> <len24>   -> reply 0x23 with header + bytes
  0x22  flash write  data = <region> <addr32> <len24> <bytes...> -> reply 0x00 [0]
        a zero-length write to region 5 at address 0 persists ("save") the config
"""
import struct


# ---------------------------------------------------------------- codec
def to_midi(data):
    out = [0xF0]
    acc = bits = 0
    for b in data:
        acc |= (b & 0xFF) << bits
        bits += 8
        while bits >= 7:
            out.append(acc & 0x7F)
            acc >>= 7
            bits -= 7
    if bits:
        out.append(acc & 0x7F)
    out.append(0xF7)
    return out


def from_midi(msg):
    if msg and msg[0] == 0xF0:
        msg = msg[1:]
    if msg and msg[-1] == 0xF7:
        msg = msg[:-1]
    out = []
    acc = bits = 0
    for b in msg:
        acc |= (b & 0x7F) << bits
        bits += 7
        while bits >= 8:
            out.append(acc & 0xFF)
            acc >>= 8
            bits -= 8
    return out


def checksum(data):
    return (~sum(data)) & 0xFF


def packet(cmd, data=()):
    data = list(data)
    n = len(data)
    return [0x00, 0x59, cmd, n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF] + data + [checksum(data)]


def parse(logical):
    """-> (cmd, data) or None if not a valid SMC-PAD packet."""
    if len(logical) < 7 or logical[0] != 0x00 or logical[1] != 0x59:
        return None
    cmd = logical[2]
    n = logical[3] | (logical[4] << 8) | (logical[5] << 16)
    data = logical[6:6 + n]
    if len(data) != n or len(logical) < 7 + n or logical[6 + n] != checksum(data):
        return None
    return cmd, data


def _rw_header(region, addr, length):
    return [region] + list(struct.pack("<I", addr)) + list(struct.pack("<I", length)[:3])


def query_packet():
    return packet(0x11)


def read_packet(region, addr, length):
    return packet(0x23, _rw_header(region, addr, length))


def write_packet(region, addr, payload):
    return packet(0x22, _rw_header(region, addr, len(payload)) + list(payload))


def save_packet(region=5):
    return packet(0x22, _rw_header(region, 0, 0))


def is_smcpad_sysex(raw):
    """raw: full sysex bytes including F0/F7."""
    return len(raw) >= 4 and raw[0] == 0xF0 and raw[1] == 0x00 and raw[2] == 0x32


# ---------------------------------------------------------------- session
import queue  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

CHUNK = 512          # the Pocket refuses reads much larger than this
RECORD_STRIDE = 26   # bytes between consecutive pad records
PADS_PER_BANK = 16


def find_pad_records(dump):
    """Pad colour records look like 09 <note> 00 7F R G B FF. Returns [(offset, note, (r,g,b))]."""
    recs = []
    i = 0
    n = len(dump)
    while i < n - 7:
        if dump[i] == 0x09 and dump[i + 2] == 0 and dump[i + 3] == 0x7F and dump[i + 7] == 0xFF:
            recs.append((i, dump[i + 1], (dump[i + 4], dump[i + 5], dump[i + 6])))
            i += 8
        else:
            i += 1
    return recs


def group_presets(recs):
    """Consecutive records 26 bytes apart form one preset; split each into banks of 16."""
    presets, cur = [], []
    for r in recs:
        if cur and r[0] - cur[-1][0] != RECORD_STRIDE:
            presets.append(cur)
            cur = []
        cur.append(r)
    if cur:
        presets.append(cur)
    out = []
    for p in presets:
        if len(p) < PADS_PER_BANK:
            continue
        banks = [p[i:i + PADS_PER_BANK] for i in range(0, len(p) - PADS_PER_BANK + 1, PADS_PER_BANK)]
        out.append([[{"addr": off + 4, "note": note, "rgb": list(rgb)} for off, note, rgb in b] for b in banks])
    return out


def attach_led(presets, dump):
    """The byte after R G B is the pad's LED brightness (MidiSuite's 'Led', 0-255)."""
    for pr in presets:
        for b in pr:
            for p in b:
                p["led"] = dump[p["addr"] + 3]
    return presets


class PadSession:
    """Talks to one SMC-PAD over its main MIDI port. send_raw(list_of_bytes) sends a SysEx message."""

    def __init__(self, send_raw):
        self.send_raw = send_raw
        self.replies = queue.Queue()
        self.lock = threading.Lock()
        self.name = ""
        self.dump = bytearray()
        self.valid_addrs = set()
        self.bank_addrs = {}

    def feed(self, raw):
        if is_smcpad_sysex(raw):
            r = parse(from_midi(raw))
            if r:
                self.replies.put(r)

    def request(self, logical, expect, timeout=1.5):
        with self.lock:
            while not self.replies.empty():
                self.replies.get_nowait()
            self.send_raw(to_midi(logical))
            deadline = time.time() + timeout
            while time.time() < deadline:
                try:
                    cmd, data = self.replies.get(timeout=0.05)
                except queue.Empty:
                    continue
                if cmd == expect:
                    return data
            raise TimeoutError("O SMC-PAD não respondeu. Feche o MidiSuite e tente novamente.")

    def identify(self):
        data = self.request(query_packet(), 0x11)
        self.name = bytes(data).split(b"\0")[0].decode("ascii", "replace")
        return self.name

    def load(self):
        """Replays the official app's read walk (also unlocks writes) and returns the colour map."""
        self.identify()
        glob = self.request(read_packet(4, 0, 12), 0x23)[8:]
        dump = bytearray()
        addr = 0
        while addr < 65536:
            data = self.request(read_packet(5, addr, CHUNK), 0x23)
            chunk = bytes(data[8:])
            dump += chunk
            addr += CHUNK
            if len(chunk) < CHUNK:
                break
            # stop once a whole chunk without any record follows the records
            if find_pad_records(dump) and not find_pad_records(chunk) and addr > CHUNK * 2:
                break
        self.dump = dump
        presets = attach_led(group_presets(find_pad_records(dump)), dump)
        self.valid_addrs = {p["addr"] for pr in presets for b in pr for p in b}
        # Each preset ends with its settings: <pad bank (0-based)> <pad curve> <aftertouch>,
        # 15 bytes after the last pad record (found by diffing a MidiSuite change).
        self.bank_addrs = {}
        meta = []
        for i, pr in enumerate(presets):
            addr = pr[-1][-1]["addr"] - 4 + RECORD_STRIDE + 15
            ok = addr < len(dump) and dump[addr] < len(pr)
            if ok:
                self.bank_addrs[i] = (addr, len(pr))
            meta.append({"bank": dump[addr] if ok else None})
        # The active preset can't be read reliably; preset 1 is the power-on default.
        return {"name": self.name, "presets": presets, "meta": meta, "active_guess": 0}

    def set_bank(self, preset, bank):
        if preset not in self.bank_addrs:
            raise ValueError("Configuração de banco não encontrada — recarregue")
        addr, count = self.bank_addrs[preset]
        if not 0 <= int(bank) < count:
            raise ValueError("Banco inválido")
        self._write(addr, [int(bank)])

    def _write(self, addr, payload):
        data = self.request(write_packet(5, addr, payload), 0x00)
        if not data or data[0] != 0:
            raise RuntimeError("O SMC-PAD recusou a gravação")

    def set_color(self, addr, rgb):
        if addr not in self.valid_addrs:
            raise ValueError("Endereço de cor inválido — recarregue as cores")
        self._write(addr, [max(0, min(255, int(v))) for v in rgb])

    def set_led(self, addr, value):
        if addr not in self.valid_addrs:
            raise ValueError("Endereço de cor inválido — recarregue as cores")
        self._write(addr + 3, [max(0, min(255, int(value)))])

    def save(self):
        data = self.request(save_packet(5), 0x00, timeout=4)
        if not data or data[0] != 0:
            raise RuntimeError("O SMC-PAD recusou salvar")

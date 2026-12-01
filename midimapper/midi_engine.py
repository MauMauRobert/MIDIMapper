"""MIDI device discovery (hot-plug), input listening and output sending."""
import logging
import re
import threading

import mido

log = logging.getLogger("midi")
_PORT_SUFFIX = re.compile(r"\s+\d+$")


def device_id(port_name):
    """'SMC-PAD Pocket 0' -> 'SMC-PAD Pocket' (rtmidi appends the port index on Windows)."""
    return _PORT_SUFFIX.sub("", port_name).strip()


class MidiEngine:
    def __init__(self, on_message, is_disabled, on_change):
        self.on_message = on_message          # fn(device, msg)
        self.is_disabled = is_disabled        # fn(device) -> bool
        self.on_change = on_change            # fn() devices/status changed
        self.ports = {}                       # port_name -> mido port
        self.status = {}                      # device -> {"connected": bool, "error": str}
        self.outputs = {}
        self.lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = False
        threading.Thread(target=self._loop, daemon=True, name="midi-scan").start()

    def rescan(self):
        self._wake.set()

    def stop(self):
        self._stop = True
        self._wake.set()
        with self.lock:
            for p in list(self.ports.values()):
                try:
                    p.close()
                except Exception:
                    pass
            self.ports.clear()
            for p in self.outputs.values():
                try:
                    p.close()
                except Exception:
                    pass
            self.outputs.clear()

    def output_names(self):
        try:
            return sorted({device_id(n) for n in mido.get_output_names()})
        except Exception:
            return []

    def _loop(self):
        while not self._stop:
            try:
                self._scan()
            except Exception:
                log.exception("scan failed")
            self._wake.wait(1.5)
            self._wake.clear()

    def _scan(self):
        try:
            names = mido.get_input_names()
        except Exception:
            names = []
        changed = False
        with self.lock:
            present = set(names)
            # close vanished or disabled ports
            for pname in list(self.ports):
                dev = device_id(pname)
                if pname not in present or self.is_disabled(dev):
                    try:
                        self.ports[pname].close()
                    except Exception:
                        pass
                    del self.ports[pname]
                    changed = True
            new_status = {}
            for pname in names:
                dev = device_id(pname)
                st = new_status.setdefault(dev, {"connected": False, "error": "", "disabled": False})
                if self.is_disabled(dev):
                    st["disabled"] = True
                    continue
                if pname not in self.ports:
                    try:
                        self.ports[pname] = mido.open_input(
                            pname, callback=lambda msg, d=dev: self._cb(d, msg))
                        changed = True
                    except Exception as e:
                        st["error"] = "Em uso por outro programa" if "MMSYSERR" in str(e) or "allocated" in str(e) else str(e)
                        continue
                st["connected"] = True
                st["error"] = ""
            if new_status != self.status:
                self.status = new_status
                changed = True
        if changed:
            self.on_change()

    def _cb(self, device, msg):
        try:
            self.on_message(device, msg)
        except Exception:
            log.exception("message handler failed")

    # ------------------------------------------------------------------
    def _output(self, device):
        port = self.outputs.get(device)
        if port is None or port.closed:
            match = [n for n in mido.get_output_names() if device_id(n) == device]
            if not match:
                raise RuntimeError(f"Saída MIDI '{device}' não encontrada")
            port = mido.open_output(match[0])
            self.outputs[device] = port
        return port

    def send_sysex(self, device, raw):
        """raw: complete SysEx bytes including F0 ... F7."""
        with self.lock:
            port = self._output(device)
            try:
                port.send(mido.Message("sysex", data=list(raw[1:-1])))
            except Exception:
                # port may have died after an unplug: reopen once
                try:
                    port.close()
                except Exception:
                    pass
                self.outputs.pop(device, None)
                self._output(device).send(mido.Message("sysex", data=list(raw[1:-1])))

    def send(self, device, kind, number, value, channel=0):
        with self.lock:
            port = self._output(device)
            ch = max(0, min(15, int(channel)))
            if kind == "note_on":
                port.send(mido.Message("note_on", note=int(number), velocity=int(value), channel=ch))
            elif kind == "note_off":
                port.send(mido.Message("note_off", note=int(number), velocity=0, channel=ch))
            elif kind == "cc":
                port.send(mido.Message("control_change", control=int(number), value=int(value), channel=ch))
            elif kind == "pc":
                port.send(mido.Message("program_change", program=int(number), channel=ch))

"""MIDIMapper main application: core logic, JS bridge, window and tray."""
import copy
import json
import logging
import os
import queue
import sys
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import webview

from . import __version__, winutil
from .actions import ActionRunner
from .config import CONFIG_DIR, ConfigStore, new_id, new_profile, normalize
from .midi_engine import MidiEngine
from .obs import OBSController
from .smcpad import PadSession

log = logging.getLogger("app")
WINDOW_TITLE = "MIDIMapper"


def is_smcpad(device):
    import re
    return bool(re.search(r"SMC-?PAD", device, re.I)) and not re.match(r"MIDI(IN|OUT)\d", device, re.I)


def resource_path(*parts):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


class Core:
    def __init__(self):
        self.cfg = ConfigStore()
        self.window = None
        self.tray = None
        self.ready = False
        self.quitting = False
        self.capture = False
        self.seen = {}                 # device -> {key: value}
        self.last = deque(maxlen=12)   # last triggered macros
        self.state_lock = threading.RLock()
        self.serial = {}               # (device,key) -> single worker executor
        self.pending = {}
        self.busy = set()
        self.auto_profile = None
        self.prev_profile = None
        self.push_q = queue.Queue()
        self.pad_sessions = {}         # device -> smcpad.PadSession

        self.runner = ActionRunner(self)
        self.obs = OBSController(lambda: self.cfg.settings, lambda: self.push("status", self.runtime()))
        self.pad_bank_lock = threading.Lock()
        self.pad_colors = {}           # device -> {"preset", "bank", "pads": [{note, rgb, led}]}
        self._pc_timers = {}
        self._connected = set()
        self.midi = MidiEngine(self.on_midi, self.is_device_disabled, self._devices_changed)
        threading.Thread(target=self._push_loop, daemon=True, name="push").start()
        threading.Thread(target=self._app_watch, daemon=True, name="appwatch").start()

    # ------------------------------------------------------------------ UI push
    def push(self, kind, data):
        self.push_q.put((kind, data))

    def _push_loop(self):
        while True:
            batch = [self.push_q.get()]
            time.sleep(0.015)
            while not self.push_q.empty() and len(batch) < 200:
                batch.append(self.push_q.get_nowait())
            if not (self.ready and self.window):
                continue
            # keep only the latest status/config snapshot of the batch
            out, kept = [], set()
            for kind, data in reversed(batch):
                if kind in ("status", "config"):
                    if kind in kept:
                        continue
                    kept.add(kind)
                out.append({"kind": kind, "data": data})
            out.reverse()
            try:
                self.window.evaluate_js(f"window.onBackend && window.onBackend({json.dumps(out)})")
            except Exception:
                pass

    def notify_error(self, msg):
        log.warning(msg)
        self.push("toast", {"type": "error", "text": str(msg)})

    def notify(self, msg):
        self.push("toast", {"type": "info", "text": str(msg)})

    # ------------------------------------------------------------------ state
    def is_device_disabled(self, device):
        return bool(self.cfg.data["devices"].get(device, {}).get("disabled"))

    def runtime(self):
        return {
            "devices": copy.deepcopy(self.midi.status),
            "seen": copy.deepcopy(self.seen),
            "obs": {"status": self.obs.status, "error": self.obs.error},
            "last": list(self.last),
            "capture": self.capture,
            "pad_colors": copy.deepcopy(self.pad_colors),
            "config_error": self.cfg.load_error,
            "config_readonly": self.cfg.readonly,
        }

    def full_state(self):
        with self.cfg.lock:
            return {"config": copy.deepcopy(self.cfg.data), "runtime": self.runtime(), "version": __version__}

    def config_changed(self, save=True):
        if save:
            try:
                self.cfg.save()
            except Exception as e:
                log.exception("save failed")
                self.notify_error(f"Não foi possível salvar: {e}")
        self.push("config", copy.deepcopy(self.cfg.data))
        if self.tray:
            try:
                self.tray.update_menu()
            except Exception:
                pass

    # ------------------------------------------------------------------ profiles
    def set_active_profile(self, pid, manual=True):
        if not self.cfg.profile(pid):
            return
        if manual:
            self.auto_profile = None
        changed = self.cfg.data["active_profile"] != pid
        self.cfg.data["active_profile"] = pid
        self.config_changed()
        if changed:
            self.apply_pad_bank()

    # ------------------------------------------------------------------ SMC-PAD bank per profile
    def apply_pad_bank(self, fresh=False):
        """Switch the SMC-PAD's Pad Bank to the one linked to the active profile (RAM only, no flash save)."""
        p = self.cfg.active_profile()
        pb = (p or {}).get("pad_bank")
        if not pb or pb.get("bank") is None or not pb.get("device"):
            return
        threading.Thread(target=self._apply_pad_bank, args=(p["id"], dict(pb), fresh),
                         daemon=True, name="padbank").start()

    def _apply_pad_bank(self, pid, pb, fresh):
        dev = pb["device"]
        with self.pad_bank_lock:
            if self.cfg.data["active_profile"] != pid:
                return  # another profile was selected meanwhile
            if not self.midi.status.get(dev, {}).get("connected"):
                return
            s = self.pad_session(dev)
            for attempt in (0, 1):
                try:
                    if fresh or attempt or not s.bank_addrs:
                        s.load()
                    targets = sorted(s.bank_addrs) if pb.get("preset") == "all" else [int(pb.get("preset") or 0)]
                    for pr in targets:
                        s.set_bank(pr, int(pb["bank"]))
                    self.refresh_pad_colors(dev)
                    return
                except Exception as e:
                    if attempt:
                        self.notify_error(f"Não foi possível trocar o Pad Bank: {e}")

    def apply_macro_pad_color(self, pid, device, key, color):
        """Paint the pad that triggers this macro (same note, in the profile's Pad Bank) and save it."""
        if not key.startswith("note:") or not is_smcpad(device):
            return
        threading.Thread(target=self._apply_macro_pad_color, args=(pid, device, int(key[5:]), color),
                         daemon=True, name="padcolor").start()

    def _apply_macro_pad_color(self, pid, device, note, color):
        rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
        with self.pad_bank_lock:
            try:
                if not self.midi.status.get(device, {}).get("connected"):
                    return
                s = self.pad_session(device)
                info = s.load()
                prof = self.cfg.profile(pid) or {}
                pb = prof.get("pad_bank") if (prof.get("pad_bank") or {}).get("device") == device else None
                if pb and pb.get("preset") == "all":
                    presets = range(len(info["presets"]))
                else:
                    presets = [int(pb.get("preset") or 0)] if pb else [0]
                painted = 0
                for pr in presets:
                    bank = pb["bank"] if pb else info["meta"][pr]["bank"]
                    if bank is None or pr >= len(info["presets"]) or bank >= len(info["presets"][pr]):
                        continue
                    for pad in info["presets"][pr][bank]:
                        if pad["note"] == note:
                            s.set_color(pad["addr"], rgb)
                            painted += 1
                if not painted:
                    self.notify_error(f"Nenhum pad com a nota {note} no Pad Bank atual — cor não aplicada")
                    return
                s.save()
                self.notify(f"Cor do pad atualizada no {device}")
                self.refresh_pad_colors(device)
            except Exception as e:
                self.notify_error(f"Não foi possível aplicar a cor do pad: {e}")

    # ------------------------------------------------------------------ live pad colours (main screen)
    def refresh_pad_colors(self, device, delay=0.0):
        """Re-read the colours of the pads in the device's active bank (debounced)."""
        old = self._pc_timers.get(device)
        if old:
            old.cancel()
        t = threading.Timer(delay, self._refresh_pad_colors, args=(device,))
        t.daemon = True
        self._pc_timers[device] = t
        t.start()

    def _refresh_pad_colors(self, device):
        with self.pad_bank_lock:
            try:
                if not self.midi.status.get(device, {}).get("connected"):
                    self.pad_colors.pop(device, None)
                else:
                    info = self.pad_session(device).load()
                    p = self.cfg.active_profile() or {}
                    pb = p.get("pad_bank") if (p.get("pad_bank") or {}).get("device") == device else None
                    preset = int(pb["preset"]) if pb and pb.get("preset") != "all" else 0
                    preset = min(preset, len(info["presets"]) - 1)
                    bank = info["meta"][preset]["bank"]
                    if bank is None:
                        return
                    self.pad_colors[device] = {
                        "preset": preset, "bank": bank,
                        "pads": [{"note": x["note"], "rgb": x["rgb"], "led": x.get("led", 255)}
                                 for x in info["presets"][preset][bank]],
                    }
            except Exception:
                log.info("pad colours unavailable for %s", device, exc_info=True)
                return
        self.push("status", self.runtime())

    def _devices_changed(self):
        self.push("status", self.runtime())
        now = {d for d, st in self.midi.status.items() if st.get("connected")}
        new = now - self._connected
        gone = self._connected - now
        self._connected = now
        for d in gone:
            if self.pad_colors.pop(d, None) is not None:
                self.push("status", self.runtime())
        p = self.cfg.active_profile()
        pb = (p or {}).get("pad_bank") or {}
        for d in new:
            if not is_smcpad(d):
                continue
            self.pad_sessions.pop(d, None)  # (re)plugged: start a fresh session
            if pb.get("device") == d:
                self.apply_pad_bank(fresh=True)  # refreshes the colours when done
            else:
                self.refresh_pad_colors(d, 0.5)

    def switch_profile_step(self, target):
        profiles = self.cfg.data["profiles"]
        if target in ("next", "prev"):
            ids = [p["id"] for p in profiles]
            i = ids.index(self.cfg.data["active_profile"])
            pid = ids[(i + (1 if target == "next" else -1)) % len(ids)]
        else:
            pid = target
        p = self.cfg.profile(pid)
        if p:
            self.set_active_profile(pid)
            self.notify(f"Perfil: {p['name']}")

    def _app_watch(self):
        me = os.getpid()
        while not self.quitting:
            time.sleep(0.5)
            try:
                if not any(p["auto_apps"] for p in self.cfg.data["profiles"]):
                    continue
                pid, name = winutil.foreground_process()
                if not name or pid == me:
                    continue
                active = self.cfg.data["active_profile"]
                match = next((p for p in self.cfg.data["profiles"]
                              if name in [a.lower() for a in p["auto_apps"]]), None)
                if match:
                    if match["id"] != active:
                        if not self.auto_profile:
                            self.prev_profile = active
                        self.auto_profile = match["id"]
                        self.set_active_profile(match["id"], manual=False)
                elif self.auto_profile and active == self.auto_profile:
                    p = self.cfg.profile(self.auto_profile)
                    self.auto_profile = None
                    if p and p.get("switch_back") and self.prev_profile and self.cfg.profile(self.prev_profile):
                        self.set_active_profile(self.prev_profile, manual=False)
            except Exception:
                log.exception("app watch")

    # ------------------------------------------------------------------ MIDI
    def pad_session(self, device):
        s = self.pad_sessions.get(device)
        if s is None:
            s = self.pad_sessions[device] = PadSession(lambda raw, d=device: self.midi.send_sysex(d, raw))
        return s

    def on_midi(self, device, msg):
        t = msg.type
        if t == "sysex":
            s = self.pad_sessions.get(device)
            if s:
                s.feed([0xF0] + list(msg.data) + [0xF7])
            return
        channel = getattr(msg, "channel", 0)
        if t in ("note_on", "note_off"):
            key = f"note:{msg.note}"
            press = t == "note_on" and msg.velocity > 0
            value = msg.velocity if press else 0
            event = "press" if press else "release"
        elif t == "control_change":
            key = f"cc:{msg.control}"
            value = msg.value
            event = "change"
        elif t == "program_change":
            key = f"pc:{msg.program}"
            value = 127
            event = "press"
        elif t == "pitchwheel":
            key = "pb"
            value = round((msg.pitch + 8192) / 16383 * 127)
            event = "change"
        else:
            return

        with self.state_lock:
            dev_seen = self.seen.setdefault(device, {})
            prev = dev_seen.get(key)
            dev_seen[key] = value
        self.push("midi", {"device": device, "key": key, "value": value, "event": event,
                           "channel": channel + 1})
        if self.capture:
            return
        macro = self.cfg.get_macro(device, key)
        if not macro or macro.get("disabled"):
            return
        ch = macro.get("channel")
        if ch and int(ch) != channel + 1:
            return
        trig = macro.get("trigger", "press")

        if event in ("press", "release"):
            if trig == "hold":
                self._submit(device, key, macro, "hold_down" if event == "press" else "hold_up", value)
            elif trig == event or (trig == "change"):
                self._submit(device, key, macro, "run", value)
            return

        # continuous controllers
        th = int(macro.get("threshold", 64))
        p = prev if prev is not None else 0
        if trig == "press":
            if p < th <= value:
                self._submit(device, key, macro, "run", value)
        elif trig == "release":
            if p >= th > value:
                self._submit(device, key, macro, "run", value)
        elif trig == "hold":
            if p < th <= value:
                self._submit(device, key, macro, "hold_down", value)
            elif p >= th > value:
                self._submit(device, key, macro, "hold_up", value)
        elif trig == "change":
            self._coalesce(device, key, macro, value)
        elif trig == "updown":
            enc = macro.get("encoder", "abs")
            direction = None
            if enc == "rel2c":
                direction = "up" if 1 <= value <= 63 else ("down" if value >= 65 else None)
            elif enc == "relbin":
                direction = "up" if value > 64 else ("down" if value < 64 else None)
            else:
                if prev is not None and value != prev:
                    direction = "up" if value > prev else "down"
                elif prev is None:
                    direction = None
            if direction:
                self._submit(device, key, macro, "run" if direction == "up" else "down", value)

    def _executor(self, device, key):
        k = (device, key)
        ex = self.serial.get(k)
        if ex is None:
            ex = self.serial[k] = ThreadPoolExecutor(max_workers=1, thread_name_prefix="macro")
        return ex

    def _submit(self, device, key, macro, phase, value):
        self._executor(device, key).submit(self._fire, device, key, macro, phase, value)

    def _coalesce(self, device, key, macro, value):
        k = (device, key)
        with self.state_lock:
            self.pending[k] = value
            if k in self.busy:
                return
            self.busy.add(k)
        self._executor(device, key).submit(self._drain, k, macro)

    def _drain(self, k, macro):
        first = True
        while True:
            with self.state_lock:
                if k not in self.pending:
                    self.busy.discard(k)
                    return
                v = self.pending.pop(k)
            self._fire(k[0], k[1], macro, "run", v, record=first)
            first = False

    def _fire(self, device, key, macro, phase, value, record=True):
        steps = macro.get("steps", [])
        if record and phase in ("run", "down", "hold_down"):
            entry = {"device": device, "key": key, "name": macro.get("name", ""),
                     "steps": [s.get("type") for s in (macro.get("steps_down", []) if phase == "down" else steps)],
                     "time": time.time(), "phase": phase}
            self.last.appendleft(entry)
            self.push("triggered", entry)
        if phase == "hold_down":
            for s in steps:
                if s.get("type") == "shortcut":
                    chords = winutil.parse_sequence(s.get("keys", ""))
                    if chords:
                        winutil.key_down(chords[0])
                else:
                    self.runner.run_steps([s], value)
        elif phase == "hold_up":
            for s in reversed(steps):
                if s.get("type") == "shortcut":
                    chords = winutil.parse_sequence(s.get("keys", ""))
                    if chords:
                        winutil.key_up(chords[0])
        elif phase == "down":
            self.runner.run_steps(macro.get("steps_down", []), value)
        else:
            self.runner.run_steps(steps, value)

    # ------------------------------------------------------------------ window
    def show_window(self):
        if self.window:
            self.window.show()
            self.window.restore()
            hwnd = winutil.find_window_by_title(WINDOW_TITLE)
            if hwnd:
                winutil.focus_hwnd(hwnd)

    def quit(self):
        self.quitting = True
        try:
            if self.tray:
                self.tray.stop()
        except Exception:
            pass
        try:
            self.midi.stop()
        except Exception:
            pass
        if self.window:
            self.window.destroy()


class Api:
    """Methods callable from JavaScript (window.pywebview.api.*)."""

    def __init__(self, core):
        self._core = core

    @property
    def _cfg(self):
        return self._core.cfg

    def get_state(self):
        return self._core.full_state()

    # ---- macros
    def save_macro(self, pid, device, key, macro, apply_color=False):
        with self._cfg.lock:
            p = self._cfg.profile(pid)
            if not p:
                return False
            p["macros"].setdefault(device, {})[key] = macro
        self._core.config_changed()
        if apply_color and macro.get("pad_color"):
            self._core.apply_macro_pad_color(pid, device, key, macro["pad_color"])
        return True

    def app_icon_info(self, target):
        try:
            from .iconcolor import icon_info
            return {"ok": True, **icon_info(target)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def delete_macro(self, pid, device, key):
        with self._cfg.lock:
            p = self._cfg.profile(pid)
            if p and key in p["macros"].get(device, {}):
                del p["macros"][device][key]
                if not p["macros"][device]:
                    del p["macros"][device]
        self._core.config_changed()
        return True

    def duplicate_macro(self, src_pid, src_dev, src_key, dst_pid, dst_dev, dst_key, overwrite=False):
        with self._cfg.lock:
            src = self._cfg.get_macro(src_dev, src_key, src_pid)
            dst = self._cfg.profile(dst_pid)
            if not src or not dst:
                return {"ok": False, "error": "Macro de origem não encontrada"}
            if dst["macros"].get(dst_dev, {}).get(dst_key) and not overwrite:
                return {"ok": False, "error": "Já existe uma macro nesse controle"}
            dst["macros"].setdefault(dst_dev, {})[dst_key] = copy.deepcopy(src)
        self._core.config_changed()
        return {"ok": True}

    def test_macro(self, macro, delay=1.5):
        def run():
            time.sleep(float(delay))
            self._core.runner.run_steps(macro.get("steps", []), 127)
        threading.Thread(target=run, daemon=True).start()
        return True

    def set_capture(self, on):
        self._core.capture = bool(on)
        return True

    # ---- profiles
    def create_profile(self, name):
        p = new_profile(name.strip() or "Novo perfil")
        self._cfg.data["profiles"].append(p)
        self._cfg.data["active_profile"] = p["id"]
        self._core.auto_profile = None
        self._core.config_changed()
        return p["id"]

    def update_profile(self, pid, name, auto_apps, switch_back, pad_bank=None):
        p = self._cfg.profile(pid)
        if not p:
            return False
        p["name"] = name.strip() or p["name"]
        p["auto_apps"] = sorted({a.strip().lower() for a in auto_apps if a.strip()})
        p["switch_back"] = bool(switch_back)
        old_pb = p.get("pad_bank")
        if pad_bank and pad_bank.get("device") and pad_bank.get("bank") is not None:
            p["pad_bank"] = {"device": pad_bank["device"], "preset": pad_bank.get("preset", 0),
                             "bank": int(pad_bank["bank"])}
        else:
            p.pop("pad_bank", None)
        self._core.config_changed()
        if pid == self._cfg.data["active_profile"] and p.get("pad_bank") != old_pb:
            self._core.apply_pad_bank()
        return True

    def delete_profile(self, pid):
        profiles = self._cfg.data["profiles"]
        if len(profiles) <= 1:
            return {"ok": False, "error": "O último perfil não pode ser excluído"}
        if pid == self._cfg.data["active_profile"]:
            return {"ok": False, "error": "Ative outro perfil antes de excluir este"}
        self._cfg.data["profiles"] = [p for p in profiles if p["id"] != pid]
        self._core.config_changed()
        return {"ok": True}

    def set_active_profile(self, pid):
        self._core.set_active_profile(pid)
        return True

    def detect_apps(self):
        return winutil.running_apps()

    def list_installed_apps(self):
        """Start-menu apps (desktop and Microsoft Store), launchable via shell:AppsFolder\\<AppID>."""
        try:
            return {"ok": True, "apps": winutil.installed_apps()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---- devices
    def update_device(self, device, nickname=None, disabled=None):
        info = self._cfg.device_info(device)
        if nickname is not None:
            info["nickname"] = nickname.strip()
        if disabled is not None:
            info["disabled"] = bool(disabled)
        self._core.config_changed()
        self._core.midi.rescan()
        return True

    def forget_device(self, device):
        self._cfg.data["devices"].pop(device, None)
        self._core.seen.pop(device, None)
        self._core.config_changed()
        return True

    def output_devices(self):
        return self._core.midi.output_names()

    def rescan(self):
        self._core.midi.rescan()
        return True

    # ---- SMC-PAD pad colours
    def pads_load(self, device):
        try:
            return {"ok": True, **self._core.pad_session(device).load()}
        except Exception as e:
            log.exception("pads_load")
            return {"ok": False, "error": str(e)}

    def pads_set(self, device, addrs, rgb):
        try:
            s = self._core.pad_session(device)
            for a in addrs:
                s.set_color(int(a), rgb)
            self._core.refresh_pad_colors(device, 0.6)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def pads_set_led(self, device, addrs, value):
        try:
            s = self._core.pad_session(device)
            for a in addrs:
                s.set_led(int(a), value)
            self._core.refresh_pad_colors(device, 0.6)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def pads_set_bank(self, device, preset, bank):
        try:
            self._core.pad_session(device).set_bank(int(preset), int(bank))
            self._core.refresh_pad_colors(device, 0.3)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def pads_save(self, device):
        try:
            self._core.pad_session(device).save()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---- settings
    def save_settings(self, settings):
        old = self._cfg.settings
        obs_changed = settings.get("obs") != old.get("obs")
        login_changed = settings.get("launch_at_login") != old.get("launch_at_login")
        self._cfg.data["settings"] = normalize({"settings": settings})["settings"]
        if login_changed:
            try:
                winutil.set_autostart(self._cfg.settings["launch_at_login"])
            except Exception as e:
                self._core.notify_error(f"Não foi possível alterar a inicialização: {e}")
        self._core.config_changed()
        if obs_changed:
            self._core.obs.reconnect()
        return True

    def obs_reconnect(self):
        self._core.obs.reconnect()
        return True

    def obs_lists(self):
        try:
            return {"ok": True, **self._core.obs.lists()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def obs_scene_items(self, scene):
        try:
            return self._core.obs.scene_items(scene)
        except Exception:
            return []

    # ---- files
    def browse(self, kind):
        w = self._core.window
        if kind == "folder":
            r = w.create_file_dialog(webview.FileDialog.FOLDER)
        else:
            types = {
                "exe": ("Programas (*.exe;*.lnk;*.bat;*.cmd)", "Todos os arquivos (*.*)"),
                "sound": ("Áudio (*.wav;*.mp3;*.wma;*.m4a)", "Todos os arquivos (*.*)"),
                "any": ("Todos os arquivos (*.*)",),
            }.get(kind, ("Todos os arquivos (*.*)",))
            r = w.create_file_dialog(webview.FileDialog.OPEN, file_types=types)
        if not r:
            return None
        return r[0] if isinstance(r, (list, tuple)) else r

    def export_macros(self):
        w = self._core.window
        r = w.create_file_dialog(webview.FileDialog.SAVE, save_filename="midimapper-macros.json",
                                 file_types=("JSON (*.json)",))
        if not r:
            return None
        path = r[0] if isinstance(r, (list, tuple)) else r
        with self._cfg.lock:
            data = {"profiles": self._cfg.data["profiles"], "devices": self._cfg.data["devices"],
                    "exported_by": "MIDIMapper", "version": 1}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return path

    def import_macros(self, mode):
        w = self._core.window
        r = w.create_file_dialog(webview.FileDialog.OPEN, file_types=("JSON (*.json)", "Todos os arquivos (*.*)"))
        if not r:
            return {"ok": False, "cancel": True}
        path = r[0] if isinstance(r, (list, tuple)) else r
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            profiles = data.get("profiles")
            if not isinstance(profiles, list) or not profiles:
                raise ValueError("Arquivo sem perfis")
            tmp = normalize({"profiles": copy.deepcopy(profiles)})["profiles"]
        except Exception as e:
            return {"ok": False, "error": f"Arquivo inválido: {e}"}
        with self._cfg.lock:
            if mode == "replace":
                self._cfg.data["profiles"] = tmp
                self._cfg.data["active_profile"] = tmp[0]["id"]
            else:
                for ip in tmp:
                    existing = next((p for p in self._cfg.data["profiles"]
                                     if p["name"].lower() == ip["name"].lower()), None)
                    if existing:
                        for dev, macros in ip["macros"].items():
                            existing["macros"].setdefault(dev, {}).update(macros)
                        existing["auto_apps"] = sorted(set(existing["auto_apps"]) | set(ip["auto_apps"]))
                    else:
                        if self._cfg.profile(ip["id"]):
                            ip["id"] = new_id()
                        self._cfg.data["profiles"].append(ip)
            for dev, info in (data.get("devices") or {}).items():
                self._cfg.data["devices"].setdefault(dev, info)
        self._core.config_changed()
        return {"ok": True}

    def reload_config(self):
        ok = self._core.cfg.reload()
        self._core.config_changed(save=False)
        self._core.push("status", self._core.runtime())
        return {"ok": ok, "error": self._core.cfg.load_error}

    def dismiss_config_error(self):
        if not self._core.cfg.readonly:
            self._core.cfg.load_error = None
            self._core.push("status", self._core.runtime())
        return True

    def open_config_folder(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        os.startfile(CONFIG_DIR)
        return True

    def quit_app(self):
        threading.Thread(target=self._core.quit, daemon=True).start()
        return True


# ---------------------------------------------------------------------- tray
def build_tray(core):
    import pystray
    from .icon import make_icon

    def profiles_menu():
        for p in core.cfg.data["profiles"]:
            yield pystray.MenuItem(
                p["name"],
                (lambda pid: lambda icon, item: core.set_active_profile(pid))(p["id"]),
                checked=(lambda pid: lambda item: core.cfg.data["active_profile"] == pid)(p["id"]),
                radio=True)

    menu = pystray.Menu(
        pystray.MenuItem("Abrir MIDIMapper", lambda icon, item: core.show_window(), default=True),
        pystray.MenuItem("Perfil", pystray.Menu(profiles_menu)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Sair", lambda icon, item: core.quit()),
    )
    icon = pystray.Icon("MIDIMapper", make_icon(64), "MIDIMapper", menu)
    icon.run_detached()
    return icon


def main():
    os.makedirs(CONFIG_DIR, exist_ok=True)
    logging.basicConfig(filename=os.path.join(CONFIG_DIR, "log.txt"), level=logging.INFO,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")

    log.info("start %s %s args=%s", __version__, sys.executable, sys.argv[1:])
    if not winutil.acquire_single_instance():
        hwnd = winutil.find_window_by_title(WINDOW_TITLE)
        if hwnd:
            winutil.user32.ShowWindow(hwnd, 5)
            winutil.focus_hwnd(hwnd)
        return

    core = Core()
    api = Api(core)
    s = core.cfg.settings
    start_hidden = ("--minimized" in sys.argv or s.get("start_minimized")) and s.get("minimize_to_tray")

    try:
        aw, ah = winutil.work_area()
        width, height = min(1220, int(aw * 0.9)), min(820, int(ah * 0.9))
    except Exception:
        width, height = 1100, 720
    window = webview.create_window(
        WINDOW_TITLE, url=resource_path("web", "index.html"), js_api=api,
        width=width, height=height, min_size=(720, 480), background_color="#0e1016",
        hidden=bool(start_hidden), text_select=False)
    core.window = window

    def on_loaded():
        core.ready = True

    def on_closing():
        if core.quitting:
            return True
        if core.cfg.settings.get("minimize_to_tray") and core.tray:
            threading.Thread(target=window.hide, daemon=True).start()
            return False
        core.quitting = True
        try:
            core.tray and core.tray.stop()
        except Exception:
            pass
        core.midi.stop()
        return True

    window.events.loaded += on_loaded
    window.events.closing += on_closing

    def started():
        try:
            core.tray = build_tray(core)
        except Exception:
            log.exception("tray failed")
        # keep autostart registry entry pointing at the current executable
        if core.cfg.settings.get("launch_at_login"):
            try:
                winutil.set_autostart(True)
            except Exception:
                pass

    webview.start(started, gui="edgechromium", debug="--debug" in sys.argv,
                  storage_path=os.path.join(CONFIG_DIR, "webview"))
    core.quitting = True
    os._exit(0)

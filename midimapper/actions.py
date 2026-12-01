"""Execution of macro steps."""
import logging
import os
import shlex
import subprocess
import time
import webbrowser

from . import audio, winutil

log = logging.getLogger("actions")
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_CONSOLE = 0x00000010


def _split_args(args):
    if not args:
        return []
    try:
        return shlex.split(args, posix=False)
    except ValueError:
        return [args]


class ActionRunner:
    def __init__(self, core):
        self.core = core
        self.sound = audio.SoundPlayer()

    def run_steps(self, steps, value=None):
        for step in steps or []:
            if step.get("disabled"):
                continue
            try:
                self.run_step(step, value)
            except Exception as e:
                log.exception("step failed")
                self.core.notify_error(f"{step.get('type')}: {e}")

    def run_step(self, s, value=None):
        t = s.get("type")
        if t == "shortcut":
            for chord in winutil.parse_sequence(s.get("keys", "")):
                winutil.press_combo(chord, int(s.get("hold_ms", 30) or 30))
                time.sleep(0.03)
        elif t == "text":
            winutil.type_text(s.get("text", ""))
            if s.get("enter"):
                winutil.press_combo(["enter"])
        elif t == "launch":
            path = os.path.expandvars(s.get("path", "").strip().strip('"'))
            if not path:
                return
            if s.get("focus_existing", True) and path.lower().endswith(".exe") and winutil.focus_process_by_exe(path):
                return
            args = _split_args(s.get("args", ""))
            if path.lower().endswith(".exe"):
                before = winutil.snapshot_windows()
                proc = subprocess.Popen([path] + args, cwd=os.path.dirname(path) or None,
                                        close_fds=True)
                # bring the new window to front so the following steps go to it
                winutil.wait_and_focus_new_window(before, os.path.basename(path), proc.pid,
                                                  float(s.get("wait_window", 6)))
            elif args:
                os.startfile(path, "open", " ".join(args))
            else:
                os.startfile(path)
        elif t == "folder":
            path = os.path.expandvars(s.get("path", "").strip().strip('"'))
            if path:
                os.startfile(path)
        elif t == "open":
            target = s.get("target", "").strip()
            if target.lower().startswith(("http://", "https://", "www.")):
                webbrowser.open(target if "://" in target else "https://" + target)
            elif target:
                os.startfile(os.path.expandvars(target))
        elif t == "command":
            cmd = s.get("command", "")
            if not cmd.strip():
                return
            shell = s.get("shell", "cmd")
            if shell == "powershell":
                argv = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd]
                flags = CREATE_NEW_CONSOLE if s.get("show_window") else CREATE_NO_WINDOW
                p = subprocess.Popen(argv, creationflags=flags)
            else:
                if s.get("show_window"):
                    p = subprocess.Popen(f'cmd /k {cmd}', creationflags=CREATE_NEW_CONSOLE)
                else:
                    p = subprocess.Popen(cmd, shell=True, creationflags=CREATE_NO_WINDOW)
            if s.get("wait"):
                p.wait()
        elif t == "sound":
            path = s.get("path", "")
            if path:
                self.sound.play(path, s.get("mode", "each"), int(s.get("volume", 100)))
        elif t == "stopsounds":
            self.sound.stop_all()
        elif t == "wait":
            time.sleep(max(0, float(s.get("ms", 0))) / 1000.0)
        elif t == "media":
            winutil.press_combo([s.get("key", "playpause")], 20)
        elif t == "volume":
            mode = s.get("mode", "up")
            amt = float(s.get("value", 5))
            if mode == "cc":
                if value is not None:
                    audio.set_volume(round(value / 127.0 * 100))
            elif mode == "set":
                audio.set_volume(amt)
            elif mode == "up":
                audio.change_volume(amt)
            elif mode == "down":
                audio.change_volume(-amt)
            elif mode in ("mute", "unmute", "toggle"):
                audio.set_mute(mode)
        elif t == "mouse":
            act = s.get("action", "left")
            if act == "move":
                winutil.mouse_move(s.get("x", 0), s.get("y", 0))
            else:
                winutil.mouse_action(act, int(s.get("amount", 1) or 1))
        elif t == "obs":
            self.core.obs.run(s, value)
        elif t == "profile":
            self.core.switch_profile_step(s.get("profile", "next"))
        elif t == "midiout":
            self.core.midi.send(s.get("device", ""), s.get("kind", "note_on"), s.get("number", 0),
                                s.get("value", 127), s.get("channel", 0))
        else:
            raise ValueError(f"Tipo de ação desconhecido: {t}")

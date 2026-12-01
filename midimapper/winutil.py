"""Windows helpers: keyboard/mouse simulation, window focus, foreground app, autostart."""
import ctypes
import os
import sys
import time
from ctypes import wintypes

import psutil

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ULONG_PTR = ctypes.c_size_t

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x01000


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT

# ---------------------------------------------------------------------------
# Key table. Physical keys are sent as scan codes (layout independent, so the
# key recorded in the UI is the key that gets pressed, also on ABNT2 keyboards).
# Value: ("sc", scancode, extended) or ("vk", virtual_key, extended)
# ---------------------------------------------------------------------------
KEYS = {
    "esc": ("sc", 0x01, False), "1": ("sc", 0x02, False), "2": ("sc", 0x03, False),
    "3": ("sc", 0x04, False), "4": ("sc", 0x05, False), "5": ("sc", 0x06, False),
    "6": ("sc", 0x07, False), "7": ("sc", 0x08, False), "8": ("sc", 0x09, False),
    "9": ("sc", 0x0A, False), "0": ("sc", 0x0B, False), "minus": ("sc", 0x0C, False),
    "equals": ("sc", 0x0D, False), "backspace": ("sc", 0x0E, False), "tab": ("sc", 0x0F, False),
    "q": ("sc", 0x10, False), "w": ("sc", 0x11, False), "e": ("sc", 0x12, False),
    "r": ("sc", 0x13, False), "t": ("sc", 0x14, False), "y": ("sc", 0x15, False),
    "u": ("sc", 0x16, False), "i": ("sc", 0x17, False), "o": ("sc", 0x18, False),
    "p": ("sc", 0x19, False), "bracketleft": ("sc", 0x1A, False), "bracketright": ("sc", 0x1B, False),
    "enter": ("sc", 0x1C, False), "ctrl": ("sc", 0x1D, False), "a": ("sc", 0x1E, False),
    "s": ("sc", 0x1F, False), "d": ("sc", 0x20, False), "f": ("sc", 0x21, False),
    "g": ("sc", 0x22, False), "h": ("sc", 0x23, False), "j": ("sc", 0x24, False),
    "k": ("sc", 0x25, False), "l": ("sc", 0x26, False), "semicolon": ("sc", 0x27, False),
    "quote": ("sc", 0x28, False), "backquote": ("sc", 0x29, False), "shift": ("sc", 0x2A, False),
    "backslash": ("sc", 0x2B, False), "z": ("sc", 0x2C, False), "x": ("sc", 0x2D, False),
    "c": ("sc", 0x2E, False), "v": ("sc", 0x2F, False), "b": ("sc", 0x30, False),
    "n": ("sc", 0x31, False), "m": ("sc", 0x32, False), "comma": ("sc", 0x33, False),
    "period": ("sc", 0x34, False), "slash": ("sc", 0x35, False), "rshift": ("sc", 0x36, False),
    "num*": ("sc", 0x37, False), "alt": ("sc", 0x38, False), "space": ("sc", 0x39, False),
    "capslock": ("sc", 0x3A, False),
    "f1": ("sc", 0x3B, False), "f2": ("sc", 0x3C, False), "f3": ("sc", 0x3D, False),
    "f4": ("sc", 0x3E, False), "f5": ("sc", 0x3F, False), "f6": ("sc", 0x40, False),
    "f7": ("sc", 0x41, False), "f8": ("sc", 0x42, False), "f9": ("sc", 0x43, False),
    "f10": ("sc", 0x44, False), "f11": ("sc", 0x57, False), "f12": ("sc", 0x58, False),
    "f13": ("sc", 0x64, False), "f14": ("sc", 0x65, False), "f15": ("sc", 0x66, False),
    "f16": ("sc", 0x67, False), "f17": ("sc", 0x68, False), "f18": ("sc", 0x69, False),
    "f19": ("sc", 0x6A, False), "f20": ("sc", 0x6B, False), "f21": ("sc", 0x6C, False),
    "f22": ("sc", 0x6D, False), "f23": ("sc", 0x6E, False), "f24": ("sc", 0x76, False),
    "scrolllock": ("sc", 0x46, False),
    "num7": ("sc", 0x47, False), "num8": ("sc", 0x48, False), "num9": ("sc", 0x49, False),
    "num-": ("sc", 0x4A, False), "num4": ("sc", 0x4B, False), "num5": ("sc", 0x4C, False),
    "num6": ("sc", 0x4D, False), "num+": ("sc", 0x4E, False), "num1": ("sc", 0x4F, False),
    "num2": ("sc", 0x50, False), "num3": ("sc", 0x51, False), "num0": ("sc", 0x52, False),
    "num.": ("sc", 0x53, False), "intlbackslash": ("sc", 0x56, False), "intlro": ("sc", 0x73, False),
    "numenter": ("sc", 0x1C, True), "rctrl": ("sc", 0x1D, True), "num/": ("sc", 0x35, True),
    "printscreen": ("sc", 0x37, True), "ralt": ("sc", 0x38, True), "home": ("sc", 0x47, True),
    "up": ("sc", 0x48, True), "pageup": ("sc", 0x49, True), "left": ("sc", 0x4B, True),
    "right": ("sc", 0x4D, True), "end": ("sc", 0x4F, True), "down": ("sc", 0x50, True),
    "pagedown": ("sc", 0x51, True), "insert": ("sc", 0x52, True), "delete": ("sc", 0x53, True),
    "win": ("sc", 0x5B, True), "rwin": ("sc", 0x5C, True), "menu": ("sc", 0x5D, True),
    # virtual-key only
    "pause": ("vk", 0x13, False), "numlock": ("vk", 0x90, True),
    "playpause": ("vk", 0xB3, True), "nexttrack": ("vk", 0xB0, True), "prevtrack": ("vk", 0xB1, True),
    "stop": ("vk", 0xB2, True), "mute": ("vk", 0xAD, True), "volumedown": ("vk", 0xAE, True),
    "volumeup": ("vk", 0xAF, True), "browserback": ("vk", 0xA6, True),
    "browserforward": ("vk", 0xA7, True), "browserrefresh": ("vk", 0xA8, True),
    "browserhome": ("vk", 0xAC, True), "launchmail": ("vk", 0xB4, True),
    "mycomputer": ("vk", 0xB6, True), "calculator": ("vk", 0xB7, True),
}

ALIASES = {
    "control": "ctrl", "lctrl": "ctrl", "lshift": "shift", "lalt": "alt", "option": "alt",
    "altgr": "ralt", "windows": "win", "super": "win", "cmd": "win", "meta": "win", "lwin": "win",
    "return": "enter", "escape": "esc", "del": "delete", "ins": "insert", "pgup": "pageup",
    "pgdn": "pagedown", "pagedn": "pagedown", "spacebar": "space", "bksp": "backspace",
    "prtsc": "printscreen", "apps": "menu", "-": "minus", "=": "equals", ",": "comma",
    ".": "period", "/": "slash", "\\": "backslash", ";": "semicolon", "'": "quote", "`": "backquote",
    "[": "bracketleft", "]": "bracketright", "arrowup": "up", "arrowdown": "down",
    "arrowleft": "left", "arrowright": "right", "volup": "volumeup", "voldown": "volumedown",
    "next": "nexttrack", "prev": "prevtrack", "previous": "prevtrack", "play": "playpause",
}

MODIFIERS = {"ctrl", "rctrl", "shift", "rshift", "alt", "ralt", "win", "rwin"}


def parse_combo(text):
    """'ctrl+shift+s' -> ['ctrl','shift','s']. Raises ValueError for unknown keys."""
    keys = []
    for raw in text.lower().replace(" ", "").split("+"):
        if not raw:
            # allows "ctrl++" (plus key) -> treat as equals with shift is ambiguous; skip
            continue
        name = ALIASES.get(raw, raw)
        if name not in KEYS:
            raise ValueError(f"Tecla desconhecida: {raw}")
        keys.append(name)
    return keys


def parse_sequence(text):
    """Comma separated chords: 'ctrl+k, ctrl+c' -> [[...], [...]]"""
    return [parse_combo(part) for part in text.split(",") if part.strip()]


def _key_input(name, up):
    kind, code, ext = KEYS[name]
    inp = INPUT(type=INPUT_KEYBOARD)
    flags = KEYEVENTF_KEYUP if up else 0
    if ext:
        flags |= KEYEVENTF_EXTENDEDKEY
    if kind == "sc":
        inp.ki = KEYBDINPUT(0, code, flags | KEYEVENTF_SCANCODE, 0, 0)
    else:
        inp.ki = KEYBDINPUT(code, 0, flags, 0, 0)
    return inp


def _send(inputs):
    if not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def key_down(names):
    for n in names:
        _send([_key_input(n, False)])
        time.sleep(0.008)


def key_up(names):
    for n in reversed(names):
        _send([_key_input(n, True)])
        time.sleep(0.008)


def press_combo(names, hold_ms=30):
    key_down(names)
    time.sleep(hold_ms / 1000.0)
    key_up(names)


def type_text(text, delay_ms=5):
    for ch in text:
        if ch == "\n":
            press_combo(["enter"], 10)
            continue
        if ch == "\r":
            continue
        if ch == "\t":
            press_combo(["tab"], 10)
            continue
        data = ch.encode("utf-16-le")
        units = [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]
        downs, ups = [], []
        for u in units:
            d = INPUT(type=INPUT_KEYBOARD)
            d.ki = KEYBDINPUT(0, u, KEYEVENTF_UNICODE, 0, 0)
            up = INPUT(type=INPUT_KEYBOARD)
            up.ki = KEYBDINPUT(0, u, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)
            downs.append(d)
            ups.append(up)
        _send(downs + ups)
        if delay_ms:
            time.sleep(delay_ms / 1000.0)


def _mouse(flags, data=0):
    inp = INPUT(type=INPUT_MOUSE)
    inp.mi = MOUSEINPUT(0, 0, ctypes.c_ulong(data & 0xFFFFFFFF).value, flags, 0, 0)
    _send([inp])


def mouse_action(action, amount=1):
    if action in ("left", "right", "middle", "double"):
        btn = "left" if action == "double" else action
        down, up = {
            "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
            "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
            "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
        }[btn]
        for _ in range(2 if action == "double" else 1):
            _mouse(down)
            time.sleep(0.02)
            _mouse(up)
            time.sleep(0.04)
    elif action == "scrollup":
        _mouse(MOUSEEVENTF_WHEEL, 120 * amount)
    elif action == "scrolldown":
        _mouse(MOUSEEVENTF_WHEEL, -120 * amount)
    elif action == "scrollright":
        _mouse(MOUSEEVENTF_HWHEEL, 120 * amount)
    elif action == "scrollleft":
        _mouse(MOUSEEVENTF_HWHEEL, -120 * amount)


def mouse_move(x, y):
    user32.SetCursorPos(int(x), int(y))


# ---------------------------------------------------------------------------
# Windows / processes
# ---------------------------------------------------------------------------
EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindow.restype = wintypes.HWND
user32.GetWindowLongW.restype = ctypes.c_long
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
GW_OWNER = 4
SW_RESTORE = 9


def window_pid(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def foreground_process():
    """Returns (pid, process_name_lower) of the focused window."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0, ""
    pid = window_pid(hwnd)
    try:
        return pid, psutil.Process(pid).name().lower()
    except Exception:
        return pid, ""


def _app_windows():
    result = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        if user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        if user32.GetWindow(hwnd, GW_OWNER):
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        result.append(hwnd)
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return result


def running_apps():
    """Names of processes that currently own a visible top-level window."""
    me = os.getpid()
    names = set()
    for hwnd in _app_windows():
        pid = window_pid(hwnd)
        if pid == me:
            continue
        try:
            names.add(psutil.Process(pid).name().lower())
        except Exception:
            pass
    names.discard("applicationframehost.exe")
    names.discard("textinputhost.exe")
    return sorted(names)


def focus_hwnd(hwnd):
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # Holding ALT while switching satisfies the foreground-lock rule; releasing it
    # after the switch means the previous app never sees a lone ALT (menu) press.
    user32.keybd_event(0x12, 0, 0, 0)
    user32.SetForegroundWindow(hwnd)
    user32.keybd_event(0x12, 0, KEYEVENTF_KEYUP, 0)
    user32.BringWindowToTop(hwnd)
    return user32.GetForegroundWindow() == hwnd


def _hwnd_exe_name(hwnd):
    try:
        return psutil.Process(window_pid(hwnd)).name().lower()
    except Exception:
        return ""


def snapshot_windows():
    return set(_app_windows())


def wait_and_focus_new_window(before, exe_name, pid=None, timeout=6.0):
    """After launching a program, focus its first new top-level window."""
    exe_name = exe_name.lower()
    end = time.time() + timeout
    while time.time() < end:
        for hwnd in _app_windows():
            if hwnd in before:
                continue
            if (pid and window_pid(hwnd) == pid) or _hwnd_exe_name(hwnd) == exe_name:
                time.sleep(0.15)
                for _ in range(3):
                    if focus_hwnd(hwnd):
                        return True
                    time.sleep(0.15)
                return False
        time.sleep(0.1)
    return False


def focus_process_by_exe(exe_path):
    """Brings a running instance of exe_path to front. Returns True if found."""
    target = os.path.normcase(os.path.abspath(exe_path))
    target_name = os.path.basename(target)
    pids = set()
    for p in psutil.process_iter(["pid", "name", "exe"]):
        try:
            exe = p.info.get("exe")
            if exe and os.path.normcase(exe) == target:
                pids.add(p.info["pid"])
            elif not exe and (p.info.get("name") or "").lower() == target_name.lower():
                pids.add(p.info["pid"])
        except Exception:
            pass
    if not pids:
        return False
    for hwnd in _app_windows():
        if window_pid(hwnd) in pids:
            focus_hwnd(hwnd)
            return True
    return False


def find_window_by_title(title):
    """Finds the real (WinForms) app window, ignoring the tray's hidden helper window."""
    found = []

    def cb(hwnd, _):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        if buf.value == title:
            cls = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cls, 256)
            if cls.value.startswith("WindowsForms"):
                found.append(hwnd)
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return found[0] if found else None


def work_area():
    class RECT(ctypes.Structure):
        _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]
    r = RECT()
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA
    try:
        scale = user32.GetDpiForSystem() / 96.0
    except Exception:
        scale = 1.0
    return (r.r - r.l) / scale, (r.b - r.t) / scale


_apps_cache = None


def installed_apps(refresh=False):
    """[{name, id}] from Get-StartApps; id works with shell:AppsFolder\\<id> (Store apps included)."""
    global _apps_cache
    if _apps_cache is not None and not refresh:
        return _apps_cache
    import json
    import subprocess
    ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
          "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True,
                         creationflags=0x08000000, timeout=30).stdout.decode("utf-8", "replace")
    data = json.loads(out or "[]")
    if isinstance(data, dict):
        data = [data]
    apps = {}
    for a in data:
        name, aid = (a.get("Name") or "").strip(), (a.get("AppID") or "").strip()
        if name and aid:
            apps.setdefault(name.lower(), {"name": name, "id": aid})
    _apps_cache = sorted(apps.values(), key=lambda x: x["name"].lower())
    return _apps_cache


# ---------------------------------------------------------------------------
# Autostart & single instance
# ---------------------------------------------------------------------------
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def launch_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "run.pyw"))
    return f'"{pyw}" "{script}" --minimized'


def set_autostart(enabled, name="MIDIMapper"):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, name)
            except FileNotFoundError:
                pass


_mutex = None


def acquire_single_instance(name="MIDIMapper_single_instance"):
    global _mutex
    _mutex = kernel32.CreateMutexW(None, False, name)
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def message_box(text, title="MIDIMapper"):
    user32.MessageBoxW(None, text, title, 0x40)

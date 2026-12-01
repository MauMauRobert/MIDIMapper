"""Persistent configuration (profiles, macros, devices, settings)."""
import copy
import json
import os
import threading
import uuid

APP_NAME = "MIDIMapper"
CONFIG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
CONFIG_FILE = os.path.join(CONFIG_DIR, "macros.json")

DEFAULT_SETTINGS = {
    "launch_at_login": False,
    "minimize_to_tray": True,
    "start_minimized": False,
    "hide_disabled_devices": False,
    "obs": {"enabled": False, "host": "localhost", "port": 4455, "password": ""},
}


def new_id():
    return uuid.uuid4().hex[:10]


def new_profile(name):
    return {"id": new_id(), "name": name, "auto_apps": [], "switch_back": True, "macros": {}}


def default_config():
    p = new_profile("Default")
    return {
        "version": 1,
        "settings": copy.deepcopy(DEFAULT_SETTINGS),
        "devices": {},
        "active_profile": p["id"],
        "profiles": [p],
    }


def _merge_defaults(dst, defaults):
    for k, v in defaults.items():
        if k not in dst:
            dst[k] = copy.deepcopy(v)
        elif isinstance(v, dict) and isinstance(dst[k], dict):
            _merge_defaults(dst[k], v)


def normalize(cfg):
    base = default_config()
    if not isinstance(cfg, dict):
        return base
    cfg.setdefault("version", 1)
    cfg.setdefault("settings", {})
    _merge_defaults(cfg["settings"], DEFAULT_SETTINGS)
    cfg.setdefault("devices", {})
    profiles = cfg.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        cfg["profiles"] = base["profiles"]
    for p in cfg["profiles"]:
        p.setdefault("id", new_id())
        p.setdefault("name", "Profile")
        p.setdefault("auto_apps", [])
        p.setdefault("switch_back", True)
        p.setdefault("macros", {})
    ids = [p["id"] for p in cfg["profiles"]]
    if cfg.get("active_profile") not in ids:
        cfg["active_profile"] = ids[0]
    return cfg


class ConfigStore:
    def __init__(self, path=CONFIG_FILE):
        self.path = path
        self.lock = threading.RLock()
        self.data = self._load()

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return normalize(json.load(f))
        except FileNotFoundError:
            return default_config()
        except Exception:
            # keep a copy of the broken file and start fresh
            try:
                os.replace(self.path, self.path + ".broken")
            except OSError:
                pass
            return default_config()

    def save(self):
        with self.lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.path)

    # ---- helpers -------------------------------------------------------
    @property
    def settings(self):
        return self.data["settings"]

    def profile(self, pid=None):
        pid = pid or self.data["active_profile"]
        for p in self.data["profiles"]:
            if p["id"] == pid:
                return p
        return None

    def active_profile(self):
        return self.profile(self.data["active_profile"])

    def get_macro(self, device, key, pid=None):
        p = self.profile(pid)
        if not p:
            return None
        return p["macros"].get(device, {}).get(key)

    def device_info(self, device):
        return self.data["devices"].setdefault(device, {"nickname": "", "disabled": False})

    def count_macros(self):
        return sum(len(m) for p in self.data["profiles"] for m in p["macros"].values())

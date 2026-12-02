"""Persistent configuration (profiles, macros, devices, settings)."""
import copy
import json
import logging
import os
import shutil
import threading
import time
import uuid

log = logging.getLogger("config")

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
    """macros.json with protection against data loss.

    - A file that can't be read right now (e.g. locked by an antivirus at login) is retried,
      never replaced by an empty config.
    - Every save keeps the previous version (macros.json.bak) and one copy per day in backups/.
    - If nothing can be read, the store goes read-only so the real file is never overwritten.
    """

    BACKUP_DAYS = 14

    def __init__(self, path=CONFIG_FILE):
        self.path = path
        self.backup_dir = os.path.join(os.path.dirname(path), "backups")
        self.lock = threading.RLock()
        self.load_error = None   # message shown in the UI when something went wrong loading
        self.readonly = False
        self.data = self._load()
        log.info("config %s: %d profiles, %d macros%s", self.path, len(self.data["profiles"]),
                 self.count_macros(), f" | {self.load_error}" if self.load_error else "")

    # ---- loading ---------------------------------------------------------
    @staticmethod
    def _read(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("profiles"), list) or not data["profiles"]:
            raise ValueError("arquivo sem perfis")
        return normalize(data)

    def _backups(self):
        files = [self.path + ".bak"]
        try:
            names = sorted((n for n in os.listdir(self.backup_dir) if n.endswith(".json")), reverse=True)
            files += [os.path.join(self.backup_dir, n) for n in names]
        except OSError:
            pass
        return [f for f in files if os.path.exists(f)]

    def _load(self):
        err = None
        exists = os.path.exists(self.path)
        if exists:
            for _ in range(12):  # ~6 s: the file may be locked for a moment right after login
                try:
                    return self._read(self.path)
                except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as e:
                    err = e  # corrupted content: retrying won't help
                    break
                except OSError as e:
                    err = e
                    time.sleep(0.5)
            log.error("could not read %s: %r", self.path, err)
        for b in self._backups():
            try:
                data = self._read(b)
            except Exception:
                continue
            self.load_error = (f"Suas macros foram restauradas do backup {os.path.basename(b)}"
                               + (f" porque o arquivo principal não pôde ser lido ({err})." if exists else "."))
            if exists and isinstance(err, (json.JSONDecodeError, ValueError, UnicodeDecodeError)):
                self._keep_broken()
            log.warning(self.load_error)
            return data
        if exists:
            # unreadable and no backup: never overwrite the user's file
            self.readonly = True
            self.load_error = (f"Não foi possível ler suas macros ({err}). Nada será salvo até que o "
                               f"arquivo possa ser lido — clique em “Tentar novamente”.")
        return default_config()

    def _keep_broken(self):
        try:
            shutil.copy2(self.path, f"{self.path}.broken-{time.strftime('%Y%m%d-%H%M%S')}")
        except OSError:
            pass

    def reload(self):
        """Retry reading from disk (used by the UI after a failed load)."""
        with self.lock:
            self.load_error = None
            self.readonly = False
            self.data = self._load()
            return not self.readonly

    # ---- saving ----------------------------------------------------------
    def _backup_current(self):
        if not os.path.exists(self.path):
            return
        try:
            shutil.copy2(self.path, self.path + ".bak")
            os.makedirs(self.backup_dir, exist_ok=True)
            daily = os.path.join(self.backup_dir, f"macros-{time.strftime('%Y-%m-%d')}.json")
            if not os.path.exists(daily):
                shutil.copy2(self.path, daily)
                old = sorted(n for n in os.listdir(self.backup_dir) if n.startswith("macros-"))
                for n in old[:-self.BACKUP_DAYS]:
                    os.remove(os.path.join(self.backup_dir, n))
        except OSError:
            log.exception("backup failed")

    def save(self):
        with self.lock:
            if self.readonly:
                raise RuntimeError("As macros não foram carregadas do disco; nada foi salvo para não apagá-las.")
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self._backup_current()
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            for _ in range(10):  # the target may be briefly locked by another program
                try:
                    os.replace(tmp, self.path)
                    return
                except PermissionError:
                    time.sleep(0.3)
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

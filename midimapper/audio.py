"""Sound playback (MCI, supports wav/mp3) and system volume control."""
import ctypes
import queue
import threading

winmm = ctypes.WinDLL("winmm")
winmm.mciSendStringW.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p)


def _mci(cmd):
    buf = ctypes.create_unicode_buffer(256)
    err = winmm.mciSendStringW(cmd, buf, 255, None)
    return err, buf.value


class SoundPlayer:
    """All MCI calls happen on one dedicated thread."""

    def __init__(self):
        self.q = queue.Queue()
        self.aliases = {}  # path -> alias
        self.counter = 0
        threading.Thread(target=self._run, daemon=True, name="sound").start()

    def play(self, path, mode="each", volume=100):
        self.q.put(("play", path, mode, volume))

    def stop_all(self):
        self.q.put(("stopall", None, None, None))

    def _alias(self, path):
        alias = self.aliases.get(path)
        if alias:
            return alias
        self.counter += 1
        alias = f"snd{self.counter}"
        kind = "mpegvideo"
        err, _ = _mci(f'open "{path}" type {kind} alias {alias}')
        if err:
            err, _ = _mci(f'open "{path}" alias {alias}')
            if err:
                return None
        self.aliases[path] = alias
        return alias

    def _run(self):
        while True:
            op, path, mode, volume = self.q.get()
            try:
                if op == "stopall":
                    for a in self.aliases.values():
                        _mci(f"stop {a}")
                    continue
                alias = self._alias(path)
                if not alias:
                    continue
                if mode == "toggle":
                    _, status = _mci(f"status {alias} mode")
                    if status == "playing":
                        _mci(f"stop {alias}")
                        continue
                _mci(f"setaudio {alias} volume to {int(max(0, min(100, volume)) * 10)}")
                _mci(f"play {alias} from 0")
            except Exception:
                pass


# ---------------------------------------------------------------------------
# System volume (pycaw / Core Audio)
# ---------------------------------------------------------------------------
_tls = threading.local()


def _endpoint():
    if not getattr(_tls, "init", False):
        import comtypes
        comtypes.CoInitialize()
        _tls.init = True
    from pycaw.pycaw import AudioUtilities
    dev = AudioUtilities.GetSpeakers()
    ep = getattr(dev, "EndpointVolume", None)
    if ep is not None:
        return ep
    # older pycaw API
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import IAudioEndpointVolume
    iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(iface, POINTER(IAudioEndpointVolume))


def get_volume():
    return round(_endpoint().GetMasterVolumeLevelScalar() * 100)


def set_volume(percent):
    ep = _endpoint()
    ep.SetMasterVolumeLevelScalar(max(0.0, min(1.0, percent / 100.0)), None)
    if percent > 0 and ep.GetMute():
        ep.SetMute(0, None)


def change_volume(delta):
    set_volume(get_volume() + delta)


def set_mute(mode):
    ep = _endpoint()
    if mode == "toggle":
        ep.SetMute(0 if ep.GetMute() else 1, None)
    else:
        ep.SetMute(1 if mode == "mute" else 0, None)

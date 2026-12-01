"""OBS Studio integration via obs-websocket v5."""
import logging
import threading
import time

log = logging.getLogger("obs")


class OBSController:
    def __init__(self, get_settings, on_status):
        self.get_settings = get_settings
        self.on_status = on_status
        self.client = None
        self.lock = threading.RLock()
        self.status = "disabled"  # disabled | connecting | connected | error
        self.error = ""
        self._wake = threading.Event()
        threading.Thread(target=self._loop, daemon=True, name="obs").start()

    # ------------------------------------------------------------------
    def _set_status(self, status, error=""):
        if status != self.status or error != self.error:
            self.status, self.error = status, error
            try:
                self.on_status()
            except Exception:
                pass

    def reconnect(self):
        with self.lock:
            self._drop()
        self._wake.set()

    def _drop(self):
        if self.client:
            try:
                self.client.disconnect()
            except Exception:
                pass
        self.client = None

    def _connect(self):
        import obsws_python as obs
        s = self.get_settings()["obs"]
        self._set_status("connecting")
        try:
            kwargs = dict(host=s.get("host") or "localhost", port=int(s.get("port") or 4455), timeout=3)
            if s.get("password"):
                kwargs["password"] = s["password"]
            client = obs.ReqClient(**kwargs)
            client.get_version()
            with self.lock:
                self.client = client
            self._set_status("connected")
        except Exception as e:
            msg = str(e) or e.__class__.__name__
            if "refused" in msg.lower() or "10061" in msg:
                msg = "OBS não está aberto ou o WebSocket está desativado"
            elif "auth" in msg.lower():
                msg = "Senha incorreta"
            self._set_status("error", msg)

    def _loop(self):
        while True:
            enabled = self.get_settings()["obs"].get("enabled")
            if not enabled:
                with self.lock:
                    self._drop()
                self._set_status("disabled")
            else:
                alive = False
                with self.lock:
                    if self.client:
                        try:
                            self.client.get_version()
                            alive = True
                        except Exception:
                            self._drop()
                if not alive:
                    self._connect()
            self._wake.wait(5)
            self._wake.clear()

    # ------------------------------------------------------------------
    def _call(self, fn):
        with self.lock:
            if not self.client:
                raise RuntimeError("OBS não conectado")
            try:
                return fn(self.client)
            except Exception as e:
                if "closed" in str(e).lower() or "socket" in str(e).lower():
                    self._drop()
                    self._set_status("error", "Conexão perdida")
                    self._wake.set()
                raise

    def lists(self):
        def f(c):
            scenes = [s["sceneName"] for s in c.get_scene_list().scenes]
            scenes.reverse()
            inputs = [i["inputName"] for i in c.get_input_list().inputs]
            try:
                hotkeys = list(c.get_hotkey_list().hotkeys)
            except Exception:
                hotkeys = []
            return {"scenes": scenes, "inputs": inputs, "hotkeys": hotkeys}
        return self._call(f)

    def scene_items(self, scene):
        return self._call(lambda c: [i["sourceName"] for i in c.get_scene_item_list(scene).scene_items])

    def run(self, step, value=None):
        op = step.get("op")
        mode = step.get("mode", "toggle")

        def f(c):
            if op == "scene":
                c.set_current_program_scene(step["scene"])
            elif op == "record":
                {"start": c.start_record, "stop": c.stop_record}.get(mode, c.toggle_record)()
            elif op == "stream":
                {"start": c.start_stream, "stop": c.stop_stream}.get(mode, c.toggle_stream)()
            elif op == "pause":
                {"start": c.pause_record, "stop": c.resume_record}.get(mode, c.toggle_record_pause)()
            elif op == "virtualcam":
                {"start": c.start_virtual_cam, "stop": c.stop_virtual_cam}.get(mode, c.toggle_virtual_cam)()
            elif op == "replay":
                if mode == "save":
                    c.save_replay_buffer()
                else:
                    {"start": c.start_replay_buffer, "stop": c.stop_replay_buffer}.get(
                        mode, c.toggle_replay_buffer)()
            elif op == "hotkey":
                c.trigger_hotkey_by_name(step["hotkey"])
            elif op == "sceneitem":
                scene, source = step["scene"], step["source"]
                item = c.get_scene_item_id(scene, source).scene_item_id
                if mode == "toggle":
                    enabled = not c.get_scene_item_enabled(scene, item).scene_item_enabled
                else:
                    enabled = mode == "start"
                c.set_scene_item_enabled(scene, item, enabled)
            elif op == "mute":
                if mode == "toggle":
                    c.toggle_input_mute(step["input"])
                else:
                    c.set_input_mute(step["input"], mode == "start")
            elif op == "volume":
                if step.get("use_value") and value is not None:
                    # squared curve gives a natural fader feel
                    mul = (value / 127.0) ** 2
                    c.set_input_volume(step["input"], vol_mul=mul)
                else:
                    c.set_input_volume(step["input"], vol_db=float(step.get("db", 0)))
        return self._call(f)

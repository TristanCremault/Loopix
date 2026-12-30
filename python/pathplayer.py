"""Parcours Auto : enregistre un tracé de souris (déplacements + clics) puis le rejoue.

Un tracé est une liste d'événements [t_ms, type, x, y, bouton] :
  type "m" = déplacement, "d" = bouton enfoncé, "u" = bouton relâché.
Les coordonnées sont celles de l'écran (pixels).
"""
import json
import os
import threading
import time

from pynput import keyboard, mouse

import rawinput
import windows
from keys import MOUSE_BUTTONS, key_token, parse_combo, split_combo, valid_token
from repeater import Repeater

MAX_EVENTS = 20000          # au-delà, l'enregistrement s'arrête tout seul
MAX_RECORD_S = 120          # durée maximale d'un enregistrement
MOVE_MIN_PX = 2             # on ignore les micro-mouvements
MOVE_MIN_DT = 0.008         # et les événements plus rapprochés que 8 ms
MOVED_BY_HAND_PX = 25       # écart qui révèle que l'utilisateur a bougé la souris
PREVIEW_POINTS = 300
CAMERA_METHODS = ("relative", "smooth", "absolute")
SMOOTH_STEP_PX = 3          # méthode « progressive » : au plus 3 pixels à la fois
SMOOTH_SETTLE_S = 0.12      # …et un court délai après le clic droit, le temps que le jeu « prenne » la souris
# Test de la caméra : trois balayages (un par méthode), chacun dans une direction différente.
CAMERA_TEST_STEPS = 60
CAMERA_TEST_STEP_PX = 5
CAMERA_TEST_DELAY = 0.012
CAMERA_TEST_LEAD = 2.0      # temps pour se préparer avant le début
CAMERA_TEST_PAUSE = 1.2
CAMERA_TEST_PLAN = (("relative", 1, 0), ("smooth", -1, 0), ("absolute", 0, -1))   # droite, gauche, haut
MAX_PASSES = 100000

BUTTON_NAMES = {obj: name for name, obj in MOUSE_BUTTONS.items()}
KEY_KINDS = ("kd", "ku")    # touche du clavier enfoncée / relâchée (token dans le 5e champ)


class _KeyRecorder:
    """Enregistre les touches du clavier (appuis et relâchements) pendant un enregistrement."""

    def __init__(self, add, ignored):
        self._add = add              # add("kd" | "ku", touche)
        self._ignored = ignored      # touches de Loopix lui-même (F8, F9...) : jamais enregistrées
        self._down = set()
        self._listener = None

    def start(self):
        self._listener = keyboard.Listener(on_press=self._press, on_release=self._release)
        self._listener.daemon = True
        self._listener.start()

    def stop(self):
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def _press(self, key):
        token = key_token(key)
        if token is None or token in self._ignored or token in self._down:  # répétition automatique : ignorée
            return
        self._down.add(token)
        self._add("kd", token)

    def _release(self, key):
        token = key_token(key)
        if token in self._down:
            self._down.discard(token)
            self._add("ku", token)

    def release_all(self):
        """Touches encore enfoncées à la fin : on les relâche pour que le tracé n'en laisse aucune coincée."""
        for token in sorted(self._down):
            self._add("ku", token)
        self._down.clear()


class PathPlayer:
    def __init__(self, store_path=None):
        self._mouse = mouse.Controller()
        self._kb = keyboard.Controller()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._store = store_path
        self.config = {
            "speed": 1.0, "passes": 1, "pause_s": 1.0,
            "stop_on_move": True, "record_clicks": True, "window": None,
            "hold_keys": None, "key_mode": "standard", "camera_mode": False, "record_keys": False,
            "camera_method": "relative",
        }
        self._test = {"running": False, "step": 0}
        self._test_thread = None
        self._ignored_tokens = set()   # touches de Loopix (raccourcis) : on ne les enregistre pas
        self.mode = "absolute"    # comment le tracé a été enregistré : "absolute" (positions) ou "relative" (caméra)
        self.events = []
        self.version = 0          # change à chaque nouveau tracé (l'interface redessine l'aperçu)
        self._preview = {"points": [], "clicks": []}
        self.count = 0            # passages terminés
        self.waiting = False
        self.last_error = None
        self._started_at = None
        self._elapsed = 0.0
        # enregistrement
        self.recording = "idle"   # idle | countdown | recording
        self.countdown = 0
        self._rec_stop = threading.Event()
        self._rec_thread = None
        self._rec_events = None
        self._load()

    # ------------------------------------------------------------------
    # configuration
    # ------------------------------------------------------------------
    def configure_from(self, data):
        try:
            speed = float(data.get("speed", 1.0))
            pause_s = float(data.get("pause_s", 1.0))
        except (TypeError, ValueError):
            raise ValueError("La vitesse et la pause doivent être des nombres.")
        if not 0.1 <= speed <= 10:
            raise ValueError("La vitesse doit être entre 0,1× et 10×.")
        if not 0 <= pause_s <= 3600:
            raise ValueError("La pause entre deux passages doit être entre 0 et 3600 s.")
        passes = data.get("passes", 1)
        if isinstance(passes, bool) or not isinstance(passes, (int, float)) or passes != int(passes) \
                or not 0 <= passes <= MAX_PASSES:
            raise ValueError("Le nombre de passages doit être un entier (0 = en boucle).")
        window = Repeater._validate_window(data.get("window"))
        key_mode = data.get("key_mode") or "standard"
        if key_mode not in ("standard", "game"):
            raise ValueError("Type d'envoi inconnu.")
        hold = data.get("hold_keys")
        if hold in (None, ""):
            hold = None
        else:
            if not isinstance(hold, str):
                raise ValueError("Touche maintenue invalide.")
            for t in split_combo(hold):  # ValueError si une touche est inconnue
                if key_mode == "game" and windows.SUPPORTED and windows.vk_for_token(t) is None:
                    raise ValueError(f"La touche « {t} » ne peut pas être maintenue en mode « Compatible jeux » : choisis « Standard ».")
        cfg = {
            "speed": speed, "passes": int(passes), "pause_s": pause_s,
            "stop_on_move": bool(data.get("stop_on_move", True)),
            "record_clicks": bool(data.get("record_clicks", True)),
            "window": window, "hold_keys": hold, "key_mode": key_mode,
            "camera_mode": bool(data.get("camera_mode", False)),
            "record_keys": bool(data.get("record_keys", False)),
            "camera_method": data.get("camera_method") or "relative",
        }
        if cfg["camera_method"] not in CAMERA_METHODS:
            raise ValueError("Méthode de caméra inconnue.")
        ignored = set()
        for name in ("hotkey", "record_hotkey"):
            if isinstance(data.get(name), str):
                try:
                    ignored.update(split_combo(data[name]))
                except ValueError:
                    pass
        if ignored:
            self._ignored_tokens = ignored
        with self._lock:
            self.config = cfg

    # ------------------------------------------------------------------
    # tracé : stockage
    # ------------------------------------------------------------------
    @staticmethod
    def _clean_events(raw, mode="absolute"):
        """Relit des événements (fichier abîmé ?) : on ne garde que ce qui est valide.

        Mode « absolute » : m (déplacement vers x, y), d / u (bouton enfoncé / relâché en x, y).
        Mode « relative » : v (déplacement de x, y), bd / bu (bouton enfoncé / relâché).
        """
        if not isinstance(raw, list):
            return []
        kinds = (("m", "d", "u") if mode == "absolute" else ("v", "bd", "bu")) + KEY_KINDS
        buttons = ("d", "u") if mode == "absolute" else ("bd", "bu")
        move = "m" if mode == "absolute" else "v"
        out, last_t = [], 0
        for ev in raw[:MAX_EVENTS]:
            if not (isinstance(ev, list) and len(ev) == 5):
                return []
            t, kind, x, y, btn = ev
            ints = all(isinstance(v, int) and not isinstance(v, bool) for v in (t, x, y))
            if not ints or t < last_t or kind not in kinds:
                return []
            if kind in KEY_KINDS:  # touche du clavier : un nom de touche valide, sans position
                if not valid_token(btn):
                    return []
                out.append([t, kind, 0, 0, btn.lower()])
                last_t = t
                continue
            if kind in buttons and btn not in MOUSE_BUTTONS:
                return []
            if mode == "relative" and kind != move:
                x = y = 0  # un bouton n'a pas de position en mode caméra
            out.append([t, kind, x, y, btn if kind in buttons else None])
            last_t = t
        return out

    def _load(self):
        if not self._store:
            return
        try:
            with open(self._store, encoding="utf-8") as f:
                data = json.load(f)
            mode = data.get("mode", "absolute") if isinstance(data, dict) else None
            events = self._clean_events(data.get("events"), mode) if mode in ("absolute", "relative") else []
        except Exception:  # fichier absent, abîmé ou de forme inattendue : on repart sans tracé
            events, mode = [], "absolute"
        self._set_events(events, save=False, mode=mode if events else "absolute")

    def _save(self):
        if not self._store:
            return
        try:
            os.makedirs(os.path.dirname(self._store), exist_ok=True)
            tmp = self._store + ".tmp"
            if self.events:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"version": 2, "mode": self.mode, "events": self.events}, f)
                os.replace(tmp, self._store)  # jamais de fichier à moitié écrit
            elif os.path.exists(self._store):
                os.remove(self._store)
        except OSError:
            pass  # le tracé reste utilisable, il ne sera simplement pas retenu

    def _set_events(self, events, save=True, mode=None):
        with self._lock:
            self.events = events
            if mode is not None:
                self.mode = mode
            self.version += 1
            self._preview = self._make_preview(events, self.mode)
        if save:
            self._save()

    @staticmethod
    def _make_preview(events, mode="absolute"):
        if mode == "relative":  # on additionne les déplacements pour dessiner le chemin parcouru
            x = y = 0
            moves, clicks = [(0, 0)], []
            for e in events:
                if e[1] == "v":
                    x, y = x + e[2], y + e[3]
                    moves.append((x, y))
                elif e[1] == "bd":
                    clicks.append([x, y])
            clicks = clicks[:100]
        else:
            moves = [(e[2], e[3]) for e in events if e[1] in ("m", "d", "u")]
            clicks = [[e[2], e[3]] for e in events if e[1] == "d"][:100]
        if len(moves) > PREVIEW_POINTS:
            step = len(moves) / PREVIEW_POINTS
            moves = [moves[int(i * step)] for i in range(PREVIEW_POINTS)] + [moves[-1]]
        return {"points": [list(p) for p in moves], "clicks": clicks}

    def clear(self):
        if self.active:
            raise ValueError("Arrête d'abord la lecture.")
        if self.recording != "idle":
            raise ValueError("Termine d'abord l'enregistrement.")
        self._set_events([], mode="absolute")

    # ------------------------------------------------------------------
    # enregistrement
    # ------------------------------------------------------------------
    def _bring_target_to_front(self):
        """Si une fenêtre est ciblée, on l'amène devant pour qu'on dessine le tracé dessus."""
        window = self.config["window"]
        if window is None:
            return
        hwnd = windows.resolve_window(window)
        if hwnd is None:
            raise ValueError("Cette fenêtre est introuvable : clique sur Actualiser.")
        if windows.window_ready(window, False):
            return  # déjà devant
        if windows.bring_to_front(hwnd) != "front":
            self.last_error = ("Windows n'a pas voulu mettre la fenêtre devant : "
                               "clique dessus pendant le compte à rebours.")

    def start_recording(self, countdown=3):
        with self._lock:
            if self.active:
                raise ValueError("Arrête d'abord la lecture.")
            if self.recording != "idle":
                return
        if self.config["camera_mode"] and not rawinput.SUPPORTED:
            raise ValueError("Le mode caméra n'existe que sous Windows.")
        self.last_error = None
        self._bring_target_to_front()
        with self._lock:
            if self.recording != "idle":
                return
            self._rec_stop.clear()
            self.recording = "countdown" if countdown > 0 else "recording"
            self.countdown = countdown
            self._rec_thread = threading.Thread(target=self._record, args=(countdown,), daemon=True)
            self._rec_thread.start()

    def stop_recording(self):
        self._rec_stop.set()
        thread = self._rec_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)

    def toggle_recording(self):
        if self.recording == "idle":
            self.start_recording(countdown=0)
        else:
            self.stop_recording()

    def _record(self, countdown):
        listener = None
        keyrec = None
        try:
            for remaining in range(countdown, 0, -1):
                self.countdown = remaining
                if self._rec_stop.wait(1):  # annulé pendant le compte à rebours
                    return
            self.countdown = 0
            if self.config["camera_mode"]:
                self._record_camera()
                return
            record_clicks = self.config["record_clicks"]
            t0 = time.perf_counter()
            x0, y0 = self._mouse.position
            events = [[0, "m", int(x0), int(y0), None]]
            self._rec_events = events
            last = [int(x0), int(y0), t0]      # dernière position gardée
            pressed = set()

            def stamp():
                return int(round((time.perf_counter() - t0) * 1000))

            def on_move(x, y):
                now = time.perf_counter()
                if abs(x - last[0]) + abs(y - last[1]) >= MOVE_MIN_PX and now - last[2] >= MOVE_MIN_DT:
                    events.append([stamp(), "m", int(x), int(y), None])
                    last[:] = [int(x), int(y), now]
                    if len(events) >= MAX_EVENTS:
                        self._rec_stop.set()

            def on_click(x, y, button, is_down):
                name = BUTTON_NAMES.get(button)
                if not record_clicks or name is None:
                    return
                events.append([stamp(), "d" if is_down else "u", int(x), int(y), name])
                (pressed.add if is_down else pressed.discard)(name)
                last[:] = [int(x), int(y), time.perf_counter()]

            def on_key(kind, token):
                events.append([stamp(), kind, 0, 0, token])
                if len(events) >= MAX_EVENTS:
                    self._rec_stop.set()

            listener = mouse.Listener(on_move=on_move, on_click=on_click)
            listener.daemon = True
            listener.start()
            if self.config["record_keys"]:
                keyrec = _KeyRecorder(on_key, self._ignored_tokens)
                keyrec.start()
            self.recording = "recording"
            self._rec_stop.wait(MAX_RECORD_S)
            listener.stop()
            listener = None
            if keyrec is not None:
                keyrec.stop()
            end = stamp()
            for name in sorted(pressed):  # bouton encore enfoncé à la fin : on le relâche
                events.append([end, "u", last[0], last[1], name])
            if keyrec is not None:
                keyrec.release_all()
            events.sort(key=lambda e: e[0])  # souris et clavier arrivent de deux fils : on remet dans l'ordre du temps
            if len(events) < 2:
                self.last_error = "Aucun mouvement enregistré : l'ancien tracé est conservé."
            else:
                self._set_events(self._clean_events(events, "absolute"), mode="absolute")
        except OSError as err:  # ex. l'écoute de la souris est impossible
            self.last_error = str(err)
        finally:
            if listener is not None:
                listener.stop()
            if keyrec is not None:
                keyrec.stop()
            self._rec_events = None
            self.countdown = 0
            self.recording = "idle"

    def _record_camera(self):
        """Enregistre les mouvements RELATIFS de la souris (ceux que lisent les jeux pour la caméra)."""
        record_buttons = self.config["record_clicks"]
        events = []
        self._rec_events = events
        lock = threading.Lock()
        pending = [0, 0]                   # déplacement pas encore écrit
        clock = {"t0": None, "last": None}
        pressed = set()

        def stamp(now):
            return int(round((now - clock["t0"]) * 1000))

        def flush(now):
            if pending[0] or pending[1]:
                events.append([stamp(now), "v", pending[0], pending[1], None])
                pending[:] = [0, 0]
                clock["last"] = now

        def on_raw(dx, dy, buttons):
            now = time.perf_counter()
            with lock:
                if clock["t0"] is None:    # le temps compte à partir du premier mouvement
                    clock["t0"] = clock["last"] = now
                pending[0] += dx
                pending[1] += dy
                wanted = list(buttons) if record_buttons else []
                if wanted:                 # un clic : on écrit d'abord le déplacement qui le précède
                    flush(now)
                    for state, name in wanted:
                        events.append([stamp(now), "bd" if state == "down" else "bu", 0, 0, name])
                        (pressed.add if state == "down" else pressed.discard)(name)
                elif now - clock["last"] >= MOVE_MIN_DT:
                    flush(now)
                if len(events) >= MAX_EVENTS:
                    self._rec_stop.set()

        def on_key(kind, token):
            now = time.perf_counter()
            with lock:
                if clock["t0"] is None:
                    clock["t0"] = clock["last"] = now
                flush(now)  # le déplacement qui précède la touche est écrit avant elle
                events.append([stamp(now), kind, 0, 0, token])
                if len(events) >= MAX_EVENTS:
                    self._rec_stop.set()

        keyrec = _KeyRecorder(on_key, self._ignored_tokens) if self.config["record_keys"] else None
        recorder = rawinput.start_recorder(on_raw)  # OSError si impossible : géré par l'appelant
        try:
            if keyrec is not None:
                keyrec.start()
            self.recording = "recording"
            self._rec_stop.wait(MAX_RECORD_S)
        finally:
            recorder.stop()
            if keyrec is not None:
                keyrec.stop()
        if keyrec is not None:
            keyrec.release_all()
        with lock:
            if clock["t0"] is not None:
                end = time.perf_counter()
                flush(end)
                for name in sorted(pressed):  # bouton encore enfoncé à la fin : on le relâche
                    events.append([stamp(end), "bu", 0, 0, name])
        events.sort(key=lambda e: e[0])
        if not events:
            self.last_error = "Aucun mouvement enregistré : l'ancien tracé est conservé."
        else:
            self._set_events(self._clean_events(events, "relative"), mode="relative")

    # ------------------------------------------------------------------
    # test de la caméra : trois balayages, un par méthode d'envoi
    # ------------------------------------------------------------------
    def start_camera_test(self):
        with self._lock:
            if self.active or self.recording != "idle":
                raise ValueError("Arrête d'abord la lecture ou l'enregistrement.")
            if not windows.SUPPORTED:
                raise ValueError("Le test de la caméra n'existe que sous Windows.")
            if self._test["running"]:
                return
        self.last_error = None
        self._bring_target_to_front()
        with self._lock:
            self._stop.clear()
            self._test = {"running": True, "step": 0}
            self._test_thread = threading.Thread(target=self._camera_test, daemon=True)
            self._test_thread.start()

    def stop_camera_test(self):
        self._stop.set()
        thread = self._test_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=3)

    def _camera_test(self):
        button = MOUSE_BUTTONS["right"]
        try:
            if self._stop.wait(CAMERA_TEST_LEAD):
                return
            for index, (method, sign_x, sign_y) in enumerate(CAMERA_TEST_PLAN, 1):
                self._test["step"] = index
                self._mouse.press(button)                 # clic droit maintenu : c'est lui qui « prend » la caméra
                try:
                    self._stop.wait(0.15)
                    for _ in range(CAMERA_TEST_STEPS):
                        if self._stop.is_set():
                            return
                        self._move_with(method, sign_x * CAMERA_TEST_STEP_PX, sign_y * CAMERA_TEST_STEP_PX)
                        self._stop.wait(CAMERA_TEST_DELAY)
                finally:
                    self._mouse.release(button)           # jamais de bouton coincé
                if index < len(CAMERA_TEST_PLAN) and self._stop.wait(CAMERA_TEST_PAUSE):
                    return
        except OSError as err:
            self.last_error = str(err)
        finally:
            self._test = {"running": False, "step": 0}

    # ------------------------------------------------------------------
    # lecture
    # ------------------------------------------------------------------
    @property
    def active(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        with self._lock:
            if self.active:
                return
            if self.recording != "idle":
                raise ValueError("Termine d'abord l'enregistrement.")
            if not self.events:
                raise ValueError("Enregistre d'abord un tracé.")
            cfg = dict(self.config)
            events = list(self.events)
            mode = self.mode
            self._stop.clear()
            self.count = 0
            self.waiting = False
            self.last_error = None
            self._elapsed = 0.0
            self._started_at = time.time()
            self._thread = threading.Thread(target=self._run, args=(cfg, events, mode), daemon=True)
            self._thread.start()

    def stop(self):
        with self._lock:
            thread = self._thread if self.active else None
            if thread is None:
                return
            self._stop.set()
        thread.join(timeout=2)

    def toggle(self):
        if self.active:
            self.stop()
        else:
            self.start()

    def _finalize(self):
        with self._lock:
            self.waiting = False
            if self._started_at is not None:
                self._elapsed = time.time() - self._started_at
                self._started_at = None

    def _window_ready(self, window):
        try:
            return windows.window_ready(window, False)
        except Exception as err:
            self.last_error = str(err) or err.__class__.__name__
            return False  # dans le doute, on ne bouge pas la souris

    def _apply(self, kind, x, y, button):
        self._mouse.position = (x, y)
        if kind == "d":
            self._mouse.press(MOUSE_BUTTONS[button])
        elif kind == "u":
            self._mouse.release(MOUSE_BUTTONS[button])

    def _hold_down(self, cfg):
        """Enfonce la touche à maintenir pendant le passage. Renvoie de quoi la relâcher."""
        combo = cfg["hold_keys"]
        if not combo:
            return None
        if cfg["key_mode"] == "game" and windows.SUPPORTED:
            return ("game", windows.key_down(split_combo(combo)))
        keys = parse_combo(combo)
        done = []
        try:
            for k in keys:
                self._kb.press(k)
                done.append(k)
        except Exception:
            for k in reversed(done):
                try:
                    self._kb.release(k)
                except Exception:
                    pass
            raise
        return ("std", keys)

    def _hold_up(self, held):
        if not held:
            return
        kind, items = held
        if kind == "game":
            windows.key_up(items)
            return
        for k in reversed(items):
            try:
                self._kb.release(k)
            except Exception:
                pass

    def _moved_by_hand(self, last_pos):
        """Vrai si la souris est ailleurs que là où Loopix l'a laissée (tu l'as bougée à la main)."""
        cx, cy = self._mouse.position
        return abs(cx - last_pos[0]) > MOVED_BY_HAND_PX or abs(cy - last_pos[1]) > MOVED_BY_HAND_PX

    def _apply_key(self, cfg, kind, token):
        """Touche du clavier du tracé : enfoncée (kd) ou relâchée (ku)."""
        up = kind == "ku"
        if cfg["key_mode"] == "game" and windows.SUPPORTED:
            windows.key_event(token, up)
            return
        key = parse_combo(token)[0]
        (self._kb.release if up else self._kb.press)(key)

    def _release_keys(self, cfg, tokens):
        for token in sorted(tokens):  # on ne laisse jamais une touche enfoncée
            try:
                self._apply_key(cfg, "ku", token)
            except Exception:
                pass

    def _move_plain(self, dx, dy):
        if windows.SUPPORTED:
            windows.mouse_move_relative(dx, dy)
        else:
            self._mouse.move(dx, dy)

    def _move_smooth(self, dx, dy):
        """Même déplacement, en petits pas (certains jeux écartent les gros sauts)."""
        steps = max(1, -(-max(abs(dx), abs(dy)) // SMOOTH_STEP_PX))
        for i in range(steps):
            sx = round(dx * (i + 1) / steps) - round(dx * i / steps)
            sy = round(dy * (i + 1) / steps) - round(dy * i / steps)
            self._move_plain(sx, sy)
            if i < steps - 1:
                self._stop.wait(0.002)

    def _move_absolute(self, dx, dy):
        if windows.SUPPORTED:
            windows.mouse_move_absolute_delta(dx, dy)
        else:
            self._mouse.move(dx, dy)

    def _move_with(self, method, dx, dy):
        {"smooth": self._move_smooth, "absolute": self._move_absolute}.get(method, self._move_plain)(dx, dy)

    def _apply_relative(self, kind, dx, dy, button, method="relative"):
        if kind == "v":
            self._move_with(method, dx, dy)
        elif kind == "bd":
            self._mouse.press(MOUSE_BUTTONS[button])
            if method == "smooth":
                self._stop.wait(SMOOTH_SETTLE_S)
        elif kind == "bu":
            self._mouse.release(MOUSE_BUTTONS[button])

    def _play_pass(self, cfg, events, mode="absolute"):
        """Un passage. Renvoie "done", "stopped" (arrêt) ou "waiting" (fenêtre pas devant)."""
        window = cfg["window"]
        if window is not None:  # on ne touche à rien tant que la fenêtre n'est pas devant
            ready = self._window_ready(window)
            self.waiting = not ready
            if not ready:
                return "waiting"
        t0 = time.perf_counter()
        last_pos = None
        last_check = 0.0
        last_hand_check = 0.0
        watch_hand = cfg["stop_on_move"] and mode == "absolute"
        pressed = set()
        keys_down = set()
        held = None
        try:
            try:
                held = self._hold_down(cfg)
            except Exception as err:
                self.last_error = str(err) or err.__class__.__name__
                return "stopped"
            for t_ms, kind, x, y, button in events:
                due = t0 + t_ms / 1000 / cfg["speed"]
                while True:
                    now = time.perf_counter()
                    if self._stop.is_set():
                        return "stopped"
                    if window is not None and now - last_check >= 0.1:
                        last_check = now
                        ready = self._window_ready(window)
                        self.waiting = not ready
                        if not ready:
                            return "waiting"
                    # On surveille la souris aussi PENDANT les attentes (ex. une touche maintenue longtemps).
                    if watch_hand and last_pos is not None and now - last_hand_check >= 0.05:
                        last_hand_check = now
                        if self._moved_by_hand(last_pos):
                            self.last_error = "Arrêté : tu as bougé la souris."
                            return "stopped"
                    if now >= due:
                        break
                    self._stop.wait(min(due - now, 0.05))
                if kind in KEY_KINDS:
                    try:
                        self._apply_key(cfg, kind, button)
                    except Exception as err:
                        self.last_error = str(err) or err.__class__.__name__
                        return "stopped"
                    (keys_down.add if kind == "kd" else keys_down.discard)(button)
                    continue
                if mode == "relative":  # caméra : mouvements relatifs, sans position d'écran
                    try:
                        self._apply_relative(kind, x, y, button, cfg["camera_method"])
                    except OSError as err:
                        self.last_error = str(err)
                        return "stopped"
                    if kind == "bd":
                        pressed.add(button)
                    elif kind == "bu":
                        pressed.discard(button)
                    continue
                if cfg["stop_on_move"] and last_pos is not None and self._moved_by_hand(last_pos):
                    self.last_error = "Arrêté : tu as bougé la souris."
                    return "stopped"
                self._apply(kind, x, y, button)
                if kind == "d":
                    pressed.add(button)
                elif kind == "u":
                    pressed.discard(button)
                last_pos = tuple(self._mouse.position)  # position réelle (l'écran peut la limiter)
            return "done"
        finally:
            self._hold_up(held)  # la touche maintenue est TOUJOURS relâchée (fin, arrêt, fenêtre quittée...)
            self._release_keys(cfg, keys_down)  # idem pour les touches enregistrées dans le tracé
            for button in pressed:  # on ne laisse jamais un bouton enfoncé
                try:
                    self._mouse.release(MOUSE_BUTTONS[button])
                except Exception:
                    pass

    def _run(self, cfg, events, mode="absolute"):
        try:
            while not self._stop.is_set():
                result = self._play_pass(cfg, events, mode)
                if result == "waiting":
                    self._stop.wait(0.2)
                    continue
                if result == "stopped":
                    break
                self.waiting = False
                self.count += 1
                if cfg["passes"] and self.count >= cfg["passes"]:
                    break
                self._stop.wait(cfg["pause_s"])
        finally:
            self._finalize()

    # ------------------------------------------------------------------
    def status(self):
        with self._lock:
            elapsed = (time.time() - self._started_at) if self._started_at else self._elapsed
            events = self.events
            rec = self._rec_events
            return {
                "active": self.active,
                "waiting": self.active and self.waiting,
                "last_error": self.last_error,
                "elapsed": round(elapsed, 1),
                "count": self.count,
                "recording": self.recording,
                "countdown": self.countdown,
                "rec_events": len(rec) if rec is not None else 0,
                "has_path": bool(events),
                "events": len(events),
                "duration_ms": events[-1][0] if events else 0,
                "clicks": sum(1 for e in events if e[1] in ("d", "bd")),
                "camera_test": {**self._test, "of": len(CAMERA_TEST_PLAN)},
                "mode": self.mode,
                "keys": sum(1 for e in events if e[1] == "kd"),
                "version": self.version,
                "preview": self._preview,
                "config": dict(self.config),
            }

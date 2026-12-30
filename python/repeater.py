"""Moteur commun : répète une action (clic ou touche) à intervalle régulier.

Utilisé par l'Auto Clicker (sans limite de durée) et l'Anti-AFK (durée totale obligatoire).
"""
import threading
import time

from pynput import keyboard, mouse

import windows
from keys import MOUSE_BUTTONS, parse_combo, split_combo

MIN_INTERVAL_MS = 10
MAX_INTERVAL_MS = 7 * 24 * 3600 * 1000
MIN_DURATION_S = 60
MAX_DURATION_S = 7 * 24 * 3600
MAX_STEPS = 20          # touches dans une séquence
MAX_STEP_PAUSE_MS = 60000
DEFAULT_STEP_PAUSE_MS = 500
MIN_FLASH_INTERVAL_MS = 5000   # mode « brièvement devant » : la fenêtre passe devant à chaque envoi
MAX_FLASH_SEQUENCE_S = 10      # une séquence ne doit pas garder la fenêtre devant trop longtemps
FLASH_IDLE_S = 1.5             # pause dans ton activité attendue avant de passer devant
FLASH_SETTLE_S = 0.15


class Repeater:
    def __init__(self, require_duration=False):
        self.require_duration = require_duration
        self._kb = keyboard.Controller()
        self._mouse = mouse.Controller()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self.config = {"action": "mouse", "target": "left", "interval_ms": 100, "duration_s": None, "window": None, "send_mode": "foreground", "key_mode": "standard"}
        self.last_error = None  # dernier problème d'envoi (affiché dans l'interface)
        self.info = None        # simple information (ex. « j'attends une pause dans ton activité »)
        self.target_info = None  # où partent les envois en arrière-plan (diagnostic)
        self.waiting = False  # actif, mais la fenêtre ciblée n'est pas au premier plan
        self._primed = None
        self.count = 0
        self._started_at = None
        self._elapsed = 0.0

    # --- configuration -------------------------------------------------
    def validate(self, action, target, interval_ms, duration_s=None, window=None, send_mode="foreground", key_mode="standard"):
        if action == "mouse":
            if target not in MOUSE_BUTTONS:
                raise ValueError("Bouton de souris inconnu.")
        elif action == "key":
            parse_combo(target)
        elif action == "sequence":
            target = self._validate_sequence(target)
        else:
            raise ValueError("Action inconnue.")

        try:
            interval_ms = float(interval_ms)
        except (TypeError, ValueError):
            raise ValueError("L'intervalle doit être un nombre.")
        if interval_ms < MIN_INTERVAL_MS:
            raise ValueError(f"L'intervalle minimum est de {MIN_INTERVAL_MS} ms.")
        if interval_ms > MAX_INTERVAL_MS:
            raise ValueError("L'intervalle maximum est de 7 jours.")

        if self.require_duration:
            try:
                duration_s = float(duration_s)
            except (TypeError, ValueError):
                raise ValueError("La durée totale doit être un nombre.")
            if duration_s < MIN_DURATION_S:
                raise ValueError("La durée totale minimum est de 1 minute.")
            if duration_s > MAX_DURATION_S:
                raise ValueError("La durée totale maximum est de 7 jours.")
            if duration_s * 1000 < interval_ms:
                raise ValueError("L'intervalle ne peut pas dépasser la durée totale.")
        else:
            duration_s = None

        window = self._validate_window(window)
        send_mode = send_mode or "foreground"
        if send_mode not in ("foreground", "background", "flash"):
            raise ValueError("Mode d'envoi inconnu.")
        if send_mode == "flash":
            if window is None:
                raise ValueError("Choisis d'abord une fenêtre pour ce mode.")
            if action == "mouse":
                raise ValueError("Ce mode ne marche que pour les touches, pas pour les clics.")
            if interval_ms < MIN_FLASH_INTERVAL_MS:
                raise ValueError(f"Ce mode demande un intervalle d'au moins {MIN_FLASH_INTERVAL_MS // 1000} s : "
                                 "la fenêtre passe devant à chaque envoi.")
            if action == "sequence" and sum(st["pause_ms"] for st in target) / 1000 > MAX_FLASH_SEQUENCE_S:
                raise ValueError(f"Séquence trop longue pour ce mode : la fenêtre resterait devant plus de {MAX_FLASH_SEQUENCE_S} s.")
        if send_mode == "background":
            if window is None:
                raise ValueError("Choisis d'abord une fenêtre pour envoyer en arrière-plan.")
            combos = [target] if action == "key" else [st["keys"] for st in target] if action == "sequence" else []
            for combo in combos:
                for t in split_combo(combo):
                    if windows.vk_for_token(t) is None:
                        raise ValueError(f"La touche « {t} » ne peut pas être envoyée en arrière-plan.")
        key_mode = key_mode or "standard"
        if key_mode not in ("standard", "game"):
            raise ValueError("Type d'envoi inconnu.")
        if key_mode == "game" and send_mode in ("foreground", "flash") and windows.SUPPORTED and action in ("key", "sequence"):
            combos = [target] if action == "key" else [st["keys"] for st in target]
            for combo in combos:
                for t in split_combo(combo):
                    if windows.vk_for_token(t) is None:
                        raise ValueError(f"La touche « {t} » ne peut pas être envoyée en mode « Compatible jeux » : choisis « Standard ».")
        return {
            "action": action, "target": target, "interval_ms": interval_ms,
            "duration_s": duration_s, "window": window, "send_mode": send_mode, "key_mode": key_mode,
        }

    @staticmethod
    def _validate_sequence(steps):
        """Séquence de touches : [{keys: "w", pause_ms: 500}, ...] (la pause suit la touche)."""
        if not isinstance(steps, list) or not steps:
            raise ValueError("Ajoute au moins une touche à la séquence.")
        if len(steps) > MAX_STEPS:
            raise ValueError(f"Une séquence contient au maximum {MAX_STEPS} touches.")
        clean = []
        for i, step in enumerate(steps, 1):
            if not isinstance(step, dict):
                raise ValueError(f"Touche {i} de la séquence invalide.")
            keys = step.get("keys")
            try:
                parse_combo(keys)
            except ValueError as err:
                raise ValueError(f"Touche {i} de la séquence : {err}")
            pause = step.get("pause_ms", DEFAULT_STEP_PAUSE_MS)
            if isinstance(pause, bool) or not isinstance(pause, (int, float)) or not 0 <= pause <= MAX_STEP_PAUSE_MS:
                raise ValueError(f"Touche {i} de la séquence : la pause doit être entre 0 et {MAX_STEP_PAUSE_MS // 1000} s.")
            clean.append({"keys": keys, "pause_ms": int(pause)})
        return clean

    @staticmethod
    def _validate_window(window):
        """Fenêtre ciblée : None (toutes) ou {hwnd, process, title}."""
        if window in (None, ""):
            return None
        if not isinstance(window, dict) or not isinstance(window.get("hwnd"), int) or isinstance(window.get("hwnd"), bool):
            raise ValueError("Fenêtre ciblée invalide.")
        if not windows.SUPPORTED:
            raise ValueError("Le choix de la fenêtre n'est disponible que sous Windows.")
        return {
            "hwnd": window["hwnd"],
            "process": str(window.get("process") or "")[:260],
            "title": str(window.get("title") or "")[:300],
        }

    def configure(self, action, target, interval_ms, duration_s=None, window=None, send_mode="foreground", key_mode="standard"):
        cfg = self.validate(action, target, interval_ms, duration_s, window, send_mode, key_mode)
        with self._lock:
            self.config = cfg

    def configure_from(self, data):
        self.configure(
            data.get("action"), data.get("target"), data.get("interval_ms"),
            data.get("duration_s"), data.get("window"), data.get("send_mode"), data.get("key_mode"),
        )

    # --- exécution -----------------------------------------------------
    @property
    def active(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        with self._lock:
            if self.active:
                return
            cfg = dict(self.config)
            self._stop.clear()
            self.count = 0
            self.waiting = False
            self.target_info = None
            self.last_error = None
            self.info = None
            self._elapsed = 0.0
            self._started_at = time.time()
            self._thread = threading.Thread(target=self._run, args=(cfg,), daemon=True)
            self._thread.start()

    def stop(self):
        with self._lock:
            thread = self._thread if self.active else None
            if thread is None:
                return
            self._stop.set()
        thread.join(timeout=1)

    def toggle(self):
        if self.active:
            self.stop()
        else:
            self.start()

    def _fire(self, kind, value, game=False, hold=0.04):
        if game and windows.SUPPORTED:  # mode « compatible jeux » : vrai code matériel + durée d'appui
            if kind == "mouse":
                button = MOUSE_BUTTONS[value]
                self._mouse.press(button)
                try:
                    self._stop.wait(hold)
                finally:
                    self._mouse.release(button)
            else:
                windows.send_key_combo(split_combo(value), hold, self._stop)
            return
        if kind == "mouse":
            self._mouse.click(MOUSE_BUTTONS[value])
        else:
            keys = parse_combo(value)
            for k in keys:
                self._kb.press(k)
            for k in reversed(keys):
                self._kb.release(k)

    def _fire_background(self, kind, value, hwnd):
        if kind == "mouse":
            self.target_info = windows.post_click(hwnd, value)
        else:
            self.target_info = windows.post_key(hwnd, split_combo(value))

    def _finalize(self):
        """Fige la durée de la session (arrêt manuel ou fin de la durée totale)."""
        with self._lock:
            self.waiting = False
            if self._started_at is not None:
                self._elapsed = time.time() - self._started_at
                self._started_at = None

    def _act(self, cfg, kind, value):
        """Un envoi (clic ou touche). Renvoie False si la fenêtre n'est pas prête : on réessaiera."""
        window = cfg["window"]
        background = cfg["send_mode"] == "background"
        hwnd = None
        ready = True
        if window is not None:
            try:
                if background:
                    hwnd = windows.resolve_window(window)
                    ready = hwnd is not None
                    if not ready:
                        self.last_error = "Fenêtre introuvable (fermée ?)."
                else:
                    ready = windows.window_ready(window, kind == "mouse")  # un clic part là où est la souris
            except Exception as err:
                ready = False  # dans le doute, on n'envoie rien
                self.last_error = str(err) or err.__class__.__name__
        if ready:
            try:
                if background:
                    if hwnd != self._primed:
                        windows.prime(hwnd)
                        self._primed = hwnd
                        self._stop.wait(0.3)
                    self._fire_background(kind, value, hwnd)
                    self.last_error = None
                else:
                    hold = max(0.005, min(windows.DEFAULT_HOLD_S, cfg["interval_ms"] / 2000))
                    self._fire(kind, value, cfg["key_mode"] == "game", hold)
                    self.last_error = None
            except Exception as err:
                ready = False  # envoi refusé (ex. jeu en administrateur) : on le dit et on réessaie
                self.last_error = str(err) or err.__class__.__name__
        self.waiting = window is not None and not ready
        if ready:
            self.count += 1
        return ready

    def _flash_cycle(self, cfg, deadline):
        """Mode « brièvement devant » : on passe la fenêtre devant, on envoie, on rend la main.

        Renvoie False si on n'a rien pu faire (on réessaiera). On n'envoie JAMAIS une touche
        tant que la fenêtre n'est pas vérifiée comme étant réellement devant.
        """
        if cfg["action"] == "sequence":
            steps = [(st["keys"], st["pause_ms"] / 1000) for st in cfg["target"]]
        else:
            steps = [(cfg["target"], 0)]
        try:
            hwnd = windows.resolve_window(cfg["window"])
            if hwnd is None:
                self.last_error = "Fenêtre introuvable (fermée ?)."
                self.waiting = True
                return False
            previous = windows.get_foreground_hwnd()
            already = previous == hwnd
            was_minimized = False
            if not already:
                if windows.idle_seconds() < FLASH_IDLE_S:
                    self.info = "J'attends une pause dans ton activité pour passer devant sans t'interrompre."
                    self.waiting = True
                    return False
                was_minimized = windows.is_minimized(hwnd)
                if not windows.force_foreground(hwnd):
                    self.last_error = "Windows n'a pas laissé Loopix mettre la fenêtre devant : rien n'a été envoyé."
                    self.waiting = True
                    return False
                self._stop.wait(FLASH_SETTLE_S)
        except Exception as err:
            self.last_error = str(err) or err.__class__.__name__
            self.waiting = True
            return False
        hold = max(0.005, min(windows.DEFAULT_HOLD_S, cfg["interval_ms"] / 2000))
        sent = True
        try:
            for i, (keys, pause) in enumerate(steps):
                if self._stop.is_set() or (deadline is not None and time.perf_counter() >= deadline):
                    break
                self._fire("key", keys, cfg["key_mode"] == "game", hold)
                self.count += 1
                if pause and i < len(steps) - 1:
                    self._stop.wait(pause)
        except Exception as err:
            sent = False
            self.last_error = str(err) or err.__class__.__name__
        finally:
            if not already:  # on rend la main, quoi qu'il arrive
                try:
                    self._stop.wait(0.1)
                    if previous and windows.is_window(previous):
                        windows.force_foreground(previous)
                    if was_minimized:
                        windows.minimize(hwnd)
                except Exception:
                    pass
        self.waiting = not sent
        if sent:
            self.last_error = None
            self.info = None
        return sent

    def _cycle(self, cfg, deadline):
        """Une répétition : une action, ou toutes les touches de la séquence dans l'ordre."""
        if cfg["send_mode"] == "flash":
            return self._flash_cycle(cfg, deadline)
        if cfg["action"] != "sequence":
            return self._act(cfg, cfg["action"], cfg["target"])
        steps = cfg["target"]
        for i, step in enumerate(steps):
            if self._stop.is_set() or (deadline is not None and time.perf_counter() >= deadline):
                return True
            if not self._act(cfg, "key", step["keys"]):
                return False
            if i < len(steps) - 1 and step["pause_ms"]:
                self._stop.wait(step["pause_ms"] / 1000)
        return True

    def _run(self, cfg):
        step = cfg["interval_ms"] / 1000
        start = time.perf_counter()
        deadline = start + cfg["duration_s"] if cfg["duration_s"] else None
        next_t = start
        self._primed = None  # fenêtre déjà « activée » pendant cette session (arrière-plan)
        try:
            while not self._stop.is_set():
                if deadline is not None and time.perf_counter() >= deadline:
                    break
                if not self._cycle(cfg, deadline):
                    self._stop.wait(0.2)
                    next_t = time.perf_counter()
                    continue
                next_t += step
                now = time.perf_counter()
                if next_t <= now:
                    next_t = now
                    continue
                wake = next_t if deadline is None else min(next_t, deadline)
                self._stop.wait(wake - now)
        finally:
            self._finalize()

    def status(self):
        with self._lock:
            elapsed = (time.time() - self._started_at) if self._started_at else self._elapsed
            duration = self.config["duration_s"]
            remaining = None
            if duration:
                remaining = max(0.0, duration - elapsed) if self._started_at else duration
            return {
                "active": self.active,
                "waiting": self.active and self.waiting,
                "target_info": self.target_info,
                "last_error": self.last_error,
                "info": self.info,
                "elapsed": round(elapsed, 1),
                "count": self.count,
                "duration": duration,
                "remaining": None if remaining is None else round(remaining, 1),
                "config": dict(self.config),
            }

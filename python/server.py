"""Backend local de Loopix. Écoute uniquement sur 127.0.0.1."""
import logging
import os
import sys
import time

# Sans console (build PyInstaller --noconsole), stdout et stderr valent None.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

from flask import Flask, jsonify, request

import windows
from hotkeys import HotkeyManager
from pathplayer import PathPlayer
from repeater import Repeater

DEFAULT_PORT = 5057
PAUSE_MAX_S = 15  # sécurité : les raccourcis reprennent seuls si l'interface oublie de les relancer

app = Flask(__name__)
logging.getLogger("werkzeug").setLevel(logging.ERROR)

# Dossier où retenir le tracé du Parcours Auto (fourni par Electron).
DATA_DIR = os.environ.get("LOOPIX_DATA")

MODULES = {
    "autoclicker": {"engine": Repeater(), "hotkeys": HotkeyManager(), "default_hotkey": "f6", "label": "l'Auto Clicker"},
    "antiafk": {"engine": Repeater(require_duration=True), "hotkeys": HotkeyManager(), "default_hotkey": "f7", "label": "l'Anti-AFK"},
    "path": {
        "engine": PathPlayer(os.path.join(DATA_DIR, "path.json") if DATA_DIR else None),
        "hotkeys": HotkeyManager(), "default_hotkey": "f8", "label": "le Parcours Auto",
    },
}
# Raccourcis supplémentaires (ne démarrent pas un module).
EXTRA_HOTKEYS = {
    "path_record": {"hotkeys": HotkeyManager(), "default_hotkey": "f9", "label": "l'enregistrement du tracé"},
}
_paused_until = 0.0


def _all_hotkeys():
    return [(n, m["hotkeys"], m["label"]) for n, m in MODULES.items()] + \
           [(n, e["hotkeys"], e["label"]) for n, e in EXTRA_HOTKEYS.items()]


def _assign_hotkey(manager, combo, callback):
    """Enregistre un raccourci, sauf s'il est déjà pris par une autre fonction."""
    held = MODULES["path"]["engine"].config.get("hold_keys")
    if held and held == combo:
        raise ValueError("Cette touche est déjà la touche maintenue du Parcours Auto.")
    for _name, other, label in _all_hotkeys():
        if other is not manager and other.combo == combo:
            raise ValueError(f"Cette touche est déjà utilisée par {label}.")
    manager.set(combo, callback)


def _check_hold_key(data):
    """La touche maintenue est « tapée » par Loopix : elle ne doit pas déclencher un de ses raccourcis."""
    hold = data.get("hold_keys")
    path_hk = MODULES["path"]["hotkeys"]
    rec_hk = EXTRA_HOTKEYS["path_record"]["hotkeys"]
    for _n, manager, _label in _all_hotkeys():
        combo = manager.combo
        if manager is path_hk and data.get("hotkey"):
            combo = data["hotkey"]
        if manager is rec_hk and data.get("record_hotkey"):
            combo = data["record_hotkey"]
        if combo and combo == hold:
            raise ValueError("Cette touche est déjà un raccourci de Loopix : choisis-en une autre à maintenir.")


def _toggle_record():
    if time.time() >= _paused_until:
        try:
            MODULES["path"]["engine"].toggle_recording()
        except ValueError as err:
            MODULES["path"]["engine"].last_error = str(err)


def _toggle(name):
    # Ignoré pendant que l'utilisateur choisit une touche dans l'interface.
    if time.time() >= _paused_until:
        try:
            MODULES[name]["engine"].toggle()
        except ValueError as err:  # ex. « Enregistre d'abord un tracé. »
            MODULES[name]["engine"].last_error = str(err)


def full_status():
    status = {
        name: {**m["engine"].status(), "hotkey": m["hotkeys"].combo}
        for name, m in MODULES.items()
    }
    status["path"]["record_hotkey"] = EXTRA_HOTKEYS["path_record"]["hotkeys"].combo
    return status


def bad_request(message):
    return jsonify({"error": message}), 400


@app.get("/health")
def health():
    return jsonify({"ok": True})


@app.get("/status")
def status():
    return jsonify(full_status())


@app.get("/windows")
def list_windows():
    if not windows.SUPPORTED:
        return jsonify({"supported": False, "windows": []})
    try:
        return jsonify({"supported": True, "windows": windows.list_windows()})
    except Exception:
        return bad_request("Impossible de lister les fenêtres.")


@app.post("/windows/test")
def windows_test():
    """Envoie quatre lettres (a, b, c, d), une par méthode, à la fenêtre choisie."""
    data = request.get_json(silent=True) or {}
    try:
        window = Repeater._validate_window(data.get("window"))
        if window is None:
            raise ValueError("Choisis d'abord une fenêtre.")
        hwnd = windows.resolve_window(window)
        if hwnd is None:
            raise ValueError("Cette fenêtre est introuvable : clique sur Actualiser.")
        target, plan = windows.test_send(hwnd)
    except (ValueError, OSError) as err:
        return bad_request(str(err))
    return jsonify({
        "target": target,
        "window": windows.window_title(hwnd),
        "plan": [{"letter": l, "method": m} for l, m in plan],
    })


@app.post("/windows/show")
def windows_show():
    """Amène la fenêtre ciblée au premier plan, pour que l'utilisateur voie laquelle c'est."""
    data = request.get_json(silent=True) or {}
    try:
        window = Repeater._validate_window(data.get("window"))
        if window is None:
            raise ValueError("Choisis d'abord une fenêtre.")
        hwnd = windows.resolve_window(window)
        if hwnd is None:
            raise ValueError("Cette fenêtre est introuvable : clique sur Actualiser.")
        result = windows.bring_to_front(hwnd)
    except (ValueError, OSError) as err:
        return bad_request(str(err))
    return jsonify({"result": result, "window": windows.window_title(hwnd)})


@app.post("/hotkeys/pause")
def hotkeys_pause():
    global _paused_until
    _paused_until = time.time() + PAUSE_MAX_S
    return jsonify({"ok": True})


@app.post("/hotkeys/resume")
def hotkeys_resume():
    global _paused_until
    _paused_until = 0.0
    return jsonify({"ok": True})


@app.post("/<name>/config")
def module_config(name):
    module = MODULES.get(name)
    if module is None:
        return bad_request("Module inconnu.")
    data = request.get_json(silent=True) or {}
    engine, hotkeys = module["engine"], module["hotkeys"]
    try:
        if name == "path" and data.get("hold_keys"):
            _check_hold_key(data)
        engine.configure_from(data)
        hotkey = data.get("hotkey")
        if hotkey and hotkey != hotkeys.combo:
            _assign_hotkey(hotkeys, hotkey, lambda n=name: _toggle(n))
        record_hotkey = data.get("record_hotkey")
        if name == "path" and record_hotkey:
            manager = EXTRA_HOTKEYS["path_record"]["hotkeys"]
            if record_hotkey != manager.combo:
                _assign_hotkey(manager, record_hotkey, _toggle_record)
    except ValueError as err:
        return bad_request(str(err))
    return jsonify(full_status())


@app.post("/<name>/start")
def module_start(name):
    if name not in MODULES:
        return bad_request("Module inconnu.")
    try:
        MODULES[name]["engine"].start()
    except ValueError as err:
        return bad_request(str(err))
    return jsonify(full_status())


@app.post("/<name>/stop")
def module_stop(name):
    if name not in MODULES:
        return bad_request("Module inconnu.")
    MODULES[name]["engine"].stop()
    return jsonify(full_status())


@app.post("/path/record/start")
def path_record_start():
    try:
        MODULES["path"]["engine"].start_recording(countdown=3)
    except ValueError as err:
        return bad_request(str(err))
    return jsonify(full_status())


@app.post("/path/record/stop")
def path_record_stop():
    MODULES["path"]["engine"].stop_recording()
    return jsonify(full_status())


@app.post("/path/camera-test")
def path_camera_test():
    try:
        MODULES["path"]["engine"].start_camera_test()
    except ValueError as err:
        return bad_request(str(err))
    return jsonify(full_status())


@app.post("/path/camera-test/stop")
def path_camera_test_stop():
    MODULES["path"]["engine"].stop_camera_test()
    return jsonify(full_status())


@app.post("/path/clear")
def path_clear():
    try:
        MODULES["path"]["engine"].clear()
    except ValueError as err:
        return bad_request(str(err))
    return jsonify(full_status())


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PORT
    windows.set_dpi_aware()  # avant tout usage de la souris
    for name, m in MODULES.items():
        m["hotkeys"].set(m["default_hotkey"], lambda n=name: _toggle(n))
    EXTRA_HOTKEYS["path_record"]["hotkeys"].set(EXTRA_HOTKEYS["path_record"]["default_hotkey"], _toggle_record)
    app.run(host="127.0.0.1", port=port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()

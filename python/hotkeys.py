from pynput import keyboard

from keys import NUMPAD_VKS, hotkey_keys


class HotkeyManager:
    """Raccourci clavier global (fonctionne même quand Loopix n'a pas le focus).

    Équivalent de pynput.keyboard.GlobalHotKeys, avec en plus la reconnaissance des touches
    du pavé numérique par leur code virtuel (qu'elles aient ou non un caractère associé).
    """

    def __init__(self):
        self._listener = None
        self.combo = None

    def set(self, combo, callback):
        keys = hotkey_keys(combo)  # lève ValueError si invalide
        self.clear()
        hotkey = keyboard.HotKey(keys, callback)
        listener = keyboard.Listener(
            on_press=lambda key: hotkey.press(self._normalize(listener, key)),
            on_release=lambda key: hotkey.release(self._normalize(listener, key)),
        )
        listener.daemon = True
        listener.start()
        self._listener = listener
        self.combo = combo

    @staticmethod
    def _normalize(listener, key):
        vk = getattr(key, "vk", None)
        if vk in NUMPAD_VKS:
            return keyboard.KeyCode.from_vk(vk)  # on garde seulement le code, pas le caractère
        return listener.canonical(key)

    def clear(self):
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

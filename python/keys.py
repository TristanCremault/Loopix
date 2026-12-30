"""Conversion des noms de touches envoyés par l'interface en objets pynput."""
from pynput import keyboard, mouse

_SPECIAL_NAMES = [
    "ctrl", "shift", "alt", "cmd", "esc", "space", "enter", "tab", "backspace",
    "delete", "home", "end", "page_up", "page_down", "up", "down", "left",
    "right", "insert", "caps_lock",
] + [f"f{i}" for i in range(1, 21)]

SPECIAL = {n: getattr(keyboard.Key, n) for n in _SPECIAL_NAMES if hasattr(keyboard.Key, n)}

# Pavé numérique (NumLock actif) : Windows signale ces touches par leur code virtuel (VK_NUMPAD0 = 96...),
# pas par un caractère. On les désigne donc par leur code, ce qui les distingue des chiffres du haut.
NUMPAD = {f"num{i}": 96 + i for i in range(10)}
NUMPAD.update({"num_multiply": 106, "num_add": 107, "num_subtract": 109, "num_decimal": 110, "num_divide": 111})
NUMPAD_VKS = set(NUMPAD.values())

MOUSE_BUTTONS = {
    "left": mouse.Button.left,
    "right": mouse.Button.right,
    "middle": mouse.Button.middle,
}


_NUMPAD_BY_VK = {vk: name for name, vk in NUMPAD.items()}


def key_token(key):
    """Touche d'un événement clavier pynput -> nom de touche Loopix ('z', 'ctrl', 'left'...), ou None.

    Le code virtuel est préféré au caractère : il désigne la touche physique, que Maj ou une
    disposition AZERTY ne changent pas.
    """
    name = getattr(key, "name", None)
    if isinstance(name, str):  # touche « spéciale » : Key.ctrl_l, Key.left, Key.f5...
        base = "alt" if name == "alt_gr" else name[:-2] if name.endswith(("_l", "_r")) else name
        return base if base in SPECIAL else None
    vk = getattr(key, "vk", None)
    if isinstance(vk, int):
        if 0x41 <= vk <= 0x5A:
            return chr(vk).lower()
        if 0x30 <= vk <= 0x39:
            return chr(vk)
        if vk in _NUMPAD_BY_VK:
            return _NUMPAD_BY_VK[vk]
    char = getattr(key, "char", None)
    if isinstance(char, str) and len(char) == 1 and char.isprintable() and not char.isspace() and char != "+":
        return char.lower()
    return None


def valid_token(token):
    """Vrai si `token` est UNE touche valide (pas une combinaison)."""
    try:
        return isinstance(token, str) and len(split_combo(token)) == 1 and "+" not in token
    except ValueError:
        return False


def split_combo(text):
    """'Ctrl+Shift+A' -> ['ctrl', 'shift', 'a']. Lève ValueError si invalide."""
    tokens = [t.strip().lower() for t in str(text).split("+") if t.strip()]
    if not tokens:
        raise ValueError("Aucune touche choisie.")
    for t in tokens:
        if t not in SPECIAL and t not in NUMPAD and len(t) != 1:
            raise ValueError(f"Touche non reconnue : {t}")
    return tokens


def parse_combo(text):
    """Renvoie la liste d'objets pynput à presser dans l'ordre (pour le Controller)."""
    out = []
    for t in split_combo(text):
        if t in SPECIAL:
            out.append(SPECIAL[t])
        elif t in NUMPAD:
            out.append(keyboard.KeyCode.from_vk(NUMPAD[t]))
        else:
            out.append(t)
    return out


def hotkey_keys(text):
    """Renvoie la liste de touches pynput à écouter (pour HotKey)."""
    out = []
    for t in split_combo(text):
        if t in SPECIAL:
            out.append(SPECIAL[t])
        elif t in NUMPAD:
            out.append(keyboard.KeyCode.from_vk(NUMPAD[t]))
        else:
            out.append(keyboard.KeyCode.from_char(t))
    return out

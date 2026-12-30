"""Accès aux fenêtres Windows : liste, fenêtre au premier plan, position du curseur.

Sur un autre système que Windows, SUPPORTED vaut False et les fonctions ne renvoient rien.
"""
import ctypes
import os
import sys
from ctypes import wintypes

SUPPORTED = sys.platform == "win32"


# Types de taille fixe : DWORD = 4 octets, WORD = 2, LONG = 4 (c'est ce que Windows attend,
# alors que ctypes.wintypes varie selon le système).
_DWORD, _WORD, _LONG = ctypes.c_uint32, ctypes.c_uint16, ctypes.c_int32


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", _WORD), ("wScan", _WORD), ("dwFlags", _DWORD),
                ("time", _DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", _LONG), ("dy", _LONG), ("mouseData", _DWORD),
                ("dwFlags", _DWORD), ("time", _DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", _DWORD), ("wParamL", _WORD), ("wParamH", _WORD)]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", _DWORD), ("u", _INPUT_UNION)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", _DWORD), ("dwTime", _DWORD)]



class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


if SUPPORTED:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    dwmapi = ctypes.WinDLL("dwmapi")
    HWND = wintypes.HWND

    user32.GetForegroundWindow.restype = HWND
    user32.IsWindow.argtypes = [HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = [HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetWindowThreadProcessId.argtypes = [HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetWindowLongW.argtypes = [HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.GetWindowRect.argtypes = [HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL

    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    dwmapi.DwmGetWindowAttribute.argtypes = [HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

    user32.PostMessageW.argtypes = [HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
    user32.MapVirtualKeyW.restype = wintypes.UINT
    user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
    user32.VkKeyScanW.restype = ctypes.c_short
    user32.GetClientRect.argtypes = [HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetClientRect.restype = wintypes.BOOL
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
    user32.GetLastInputInfo.restype = wintypes.BOOL
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.AttachThreadInput.restype = wintypes.BOOL
    user32.BringWindowToTop.argtypes = [HWND]
    user32.BringWindowToTop.restype = wintypes.BOOL
    kernel32.GetTickCount.restype = wintypes.DWORD
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    user32.IsIconic.argtypes = [HWND]
    user32.IsIconic.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.SetForegroundWindow.argtypes = [HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.FlashWindow.argtypes = [HWND, wintypes.BOOL]
    user32.FlashWindow.restype = wintypes.BOOL
    user32.GetClassNameW.argtypes = [HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.EnumChildWindows.argtypes = [HWND, WNDENUMPROC, wintypes.LPARAM]
    user32.EnumChildWindows.restype = wintypes.BOOL
    user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(GUITHREADINFO)]
    user32.GetGUIThreadInfo.restype = wintypes.BOOL
    user32.GetWindow.argtypes = [HWND, wintypes.UINT]
    user32.GetWindow.restype = HWND
    user32.GetAncestor.argtypes = [HWND, wintypes.UINT]
    user32.GetAncestor.restype = HWND
    user32.ChildWindowFromPointEx.argtypes = [HWND, wintypes.POINT, wintypes.UINT]
    user32.ChildWindowFromPointEx.restype = HWND
    user32.MapWindowPoints.argtypes = [HWND, HWND, ctypes.POINTER(wintypes.POINT), wintypes.UINT]
    user32.MapWindowPoints.restype = ctypes.c_int

    _GWL_EXSTYLE = -20
    _WS_EX_TOOLWINDOW = 0x00000080
    _WS_EX_APPWINDOW = 0x00040000
    _DWMWA_CLOAKED = 14
    _GW_OWNER = 4
    _SYSTEM_TITLES = {"Program Manager", "Windows Input Experience", "Microsoft Text Input Application",
                      "Default IME", "MSCTFIME UI"}
    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def set_dpi_aware():
    """Coordonnées en vrais pixels. Sans ça, sur un écran agrandi (125 %, 150 %...), la souris
    atterrirait à côté de l'endroit enregistré."""
    if not SUPPORTED:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # une valeur par écran
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def _title(hwnd):
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _process_name(hwnd):
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
        return ""
    finally:
        kernel32.CloseHandle(handle)


def _info(hwnd):
    return {"hwnd": int(hwnd), "title": _title(hwnd), "process": _process_name(hwnd)}


def _is_listable(hwnd):
    if not user32.IsWindowVisible(hwnd) or not _title(hwnd):
        return False
    cloaked = wintypes.DWORD(0)
    if dwmapi.DwmGetWindowAttribute(hwnd, _DWMWA_CLOAKED, ctypes.byref(cloaked), 4) == 0 and cloaked.value:
        return False  # fenêtres fantômes (applications UWP suspendues...)
    style = user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
    if style & _WS_EX_TOOLWINDOW and not style & _WS_EX_APPWINDOW:
        return False
    # Fenêtre « possédée » par une autre (boîte de dialogue, popup...) : pas dans la barre des tâches.
    try:
        if user32.GetWindow(hwnd, _GW_OWNER) and not style & _WS_EX_APPWINDOW:
            return False
    except Exception:
        pass
    # Fenêtres techniques de Windows qui ne sont pas de vraies applis.
    if _title(hwnd) in _SYSTEM_TITLES:
        return False
    return True


def list_windows():
    """Fenêtres ouvertes et visibles : [{hwnd, title, process}, ...]."""
    if not SUPPORTED:
        return []
    found = []

    def callback(hwnd, _lparam):
        if hwnd and _is_listable(hwnd):
            found.append(_info(hwnd))
        return True

    proc = WNDENUMPROC(callback)  # référence gardée pendant tout l'appel
    user32.EnumWindows(proc, 0)
    seen, out = set(), []
    for w in found:
        if w["hwnd"] not in seen and w["title"] != "Loopix":
            seen.add(w["hwnd"])
            out.append(w)
    return out


def foreground():
    """Fenêtre actuellement au premier plan, ou None."""
    if not SUPPORTED:
        return None
    hwnd = user32.GetForegroundWindow()
    return _info(hwnd) if hwnd else None


def is_window(hwnd):
    return SUPPORTED and bool(user32.IsWindow(hwnd))


def cursor_in_window(hwnd):
    if not SUPPORTED:
        return False
    rect, pt = wintypes.RECT(), wintypes.POINT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)) or not user32.GetCursorPos(ctypes.byref(pt)):
        return False
    return rect.left <= pt.x < rect.right and rect.top <= pt.y < rect.bottom


def window_ready(target, needs_cursor=False):
    """True si la fenêtre ciblée est au premier plan (et, pour un clic, sous le curseur).

    Si la fenêtre d'origine a été fermée (ex. Roblox relancé), on la retrouve par le nom du programme.
    """
    fg = foreground()
    if fg is None:
        return False
    same = fg["hwnd"] == target["hwnd"]
    if not same and not is_window(target["hwnd"]):
        same = bool(target.get("process")) and fg["process"].lower() == target["process"].lower()
    if not same:
        return False
    return cursor_in_window(fg["hwnd"]) if needs_cursor else True


# ---------------------------------------------------------------------------
# Envoi direct dans une fenêtre (mode « arrière-plan », expérimental)
# On poste des messages Windows à la fenêtre : elle n'a pas besoin d'être au premier plan,
# mais beaucoup de jeux ignorent ces messages et ne lisent que le vrai clavier / la vraie souris.
# ---------------------------------------------------------------------------
WM_MOUSEMOVE, WM_KEYDOWN, WM_KEYUP = 0x0200, 0x0100, 0x0101
_MOUSE_MESSAGES = {  # bouton -> (appui, relâchement, drapeau MK_* pendant l'appui)
    "left": (0x0201, 0x0202, 0x0001),
    "right": (0x0204, 0x0205, 0x0002),
    "middle": (0x0207, 0x0208, 0x0010),
}

_VK_NAMES = {
    "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "esc": 0x1B, "space": 0x20, "enter": 0x0D, "tab": 0x09,
    "backspace": 0x08, "delete": 0x2E, "home": 0x24, "end": 0x23, "page_up": 0x21, "page_down": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "insert": 0x2D, "caps_lock": 0x14,
    "num_multiply": 0x6A, "num_add": 0x6B, "num_subtract": 0x6D, "num_decimal": 0x6E, "num_divide": 0x6F,
}
_VK_NAMES.update({f"f{i}": 0x70 + i - 1 for i in range(1, 21)})
_VK_NAMES.update({f"num{i}": 0x60 + i for i in range(10)})
_EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x6F}


def vk_for_token(token):
    """'a' -> 0x41, 'f6' -> 0x75... None si on ne sait pas la convertir."""
    if token in _VK_NAMES:
        return _VK_NAMES[token]
    if len(token) == 1:
        if token.isascii() and token.isalnum():
            return ord(token.upper())  # pour A-Z et 0-9, le code virtuel est le code ASCII
        if SUPPORTED:
            res = user32.VkKeyScanW(token) & 0xFFFF
            if res != 0xFFFF:
                return res & 0xFF  # octet bas = touche, octet haut = état de Maj (ignoré)
    return None


def key_lparam(scan_code, up=False, extended=False):
    """Paramètre lParam d'un message clavier (répétition 1, code de balayage, drapeaux)."""
    lp = 1 | (scan_code & 0xFF) << 16
    if extended:
        lp |= 1 << 24
    if up:
        lp |= (1 << 30) | (1 << 31)
    return lp


def mouse_lparam(x, y):
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


def resolve_window(target):
    """Handle de la fenêtre ciblée (ou, si elle est fermée, d'une fenêtre du même programme)."""
    if is_window(target["hwnd"]):
        return target["hwnd"]
    proc = (target.get("process") or "").lower()
    if not proc:
        return None
    for w in list_windows():
        if w["process"].lower() == proc:
            return w["hwnd"]
    return None


WM_CHAR = 0x0102
_TEXT_CLASS_HINTS = ("edit", "richedit", "scintilla", "textbox")  # Edit, RichEditD2DPT, Scintilla...
_CHAR_TOKENS = {"space": " ", "enter": "\r", "tab": "\t", "backspace": "\b",
                "num_add": "+", "num_subtract": "-", "num_multiply": "*", "num_divide": "/", "num_decimal": "."}
_CHAR_TOKENS.update({f"num{i}": str(i) for i in range(10)})


def char_for_tokens(tokens):
    """Caractère qu'écrirait cette touche (ou combinaison), ou None (Ctrl+A, flèches, Maj seule...)."""
    if not tokens or {"ctrl", "alt", "cmd"} & set(tokens):
        return None
    last = tokens[-1]
    shift = "shift" in tokens[:-1]
    if last in _CHAR_TOKENS:
        return _CHAR_TOKENS[last]
    if len(last) == 1:
        return last.upper() if shift and last.isalpha() else last
    return None


def _class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _is_text_input(hwnd):
    name = _class_name(hwnd).lower()
    return any(h in name for h in _TEXT_CLASS_HINTS)


def find_input_target(hwnd):
    """Sous-fenêtre qui reçoit vraiment la saisie (ex. la zone de texte du Bloc-notes).

    Les programmes écrivent rarement dans la fenêtre principale : le texte va dans une
    sous-fenêtre. Ordre : le focus du programme s'il ressemble à une zone de texte, puis la
    première zone de texte trouvée, puis le focus, et en dernier recours la fenêtre elle-même.
    """
    hwnd = int(hwnd)
    focus = 0
    tid = user32.GetWindowThreadProcessId(hwnd, None)
    info = GUITHREADINFO()
    info.cbSize = ctypes.sizeof(info)
    if user32.GetGUIThreadInfo(tid, ctypes.byref(info)) and info.hwndFocus:
        candidate = int(info.hwndFocus)
        if candidate != hwnd and int(user32.GetAncestor(candidate, 2) or 0) == hwnd:  # 2 = GA_ROOT
            focus = candidate
    if focus and _is_text_input(focus):
        return focus
    found = []

    def callback(child, _lparam):
        if _is_text_input(child):
            found.append(int(child))
            return False  # on s'arrête à la première
        return True

    proc = WNDENUMPROC(callback)
    user32.EnumChildWindows(hwnd, proc, 0)
    if found:
        return found[0]
    return focus or hwnd


def _deepest_child_at(hwnd, x, y):
    """Sous-fenêtre la plus profonde au point (x, y) de la fenêtre, avec les coordonnées dans celle-ci."""
    current = int(hwnd)
    for _ in range(8):
        pt = wintypes.POINT(x, y)
        child = user32.ChildWindowFromPointEx(current, pt, 0x0003)  # ignore invisibles et désactivées
        if not child or int(child) == current:
            break
        user32.MapWindowPoints(current, child, ctypes.byref(pt), 1)
        current, x, y = int(child), pt.x, pt.y
    return current, x, y


def _describe(top, target):
    where = "fenêtre principale" if int(target) == int(top) else "sous-fenêtre"
    title = window_title(top)
    suffix = f" de « {title} »" if title else ""
    return f"{_class_name(target)} · {where}{suffix}"


def _post(hwnd, msg, wparam, lparam):
    if not user32.PostMessageW(hwnd, msg, wparam, lparam):
        raise OSError("Windows a refusé l'envoi (fenêtre lancée en administrateur ?).")


def post_click(hwnd, button):
    """Clic au centre de la fenêtre, envoyé à la sous-fenêtre qui s'y trouve. Renvoie la cible."""
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        raise OSError("Fenêtre introuvable.")
    target, x, y = _deepest_child_at(hwnd, (rect.right - rect.left) // 2, (rect.bottom - rect.top) // 2)
    lp = mouse_lparam(x, y)
    down, up, flag = _MOUSE_MESSAGES[button]
    _post(target, WM_MOUSEMOVE, 0, lp)
    _post(target, down, flag, lp)
    _post(target, up, 0, lp)
    return _describe(hwnd, target)


# ---------------------------------------------------------------------------
# Envoi « compatible jeux » : touches avec leur code matériel (scancode), comme un vrai clavier.
# pynput envoie les lettres comme du texte (Unicode) et sans durée d'appui : Roblox et la plupart
# des jeux ignorent ça.
# ---------------------------------------------------------------------------
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x0001, 0x0002, 0x0008
INPUT_KEYBOARD = 1
DEFAULT_HOLD_S = 0.04  # durée d'appui : un appui instantané peut passer inaperçu d'un jeu


def _send_scancode(vk, up):
    scan = user32.MapVirtualKeyW(vk, 0)  # 0 = MAPVK_VK_TO_VSC
    if not scan:
        raise OSError(f"Cette touche n'a pas de code matériel (vk {vk}).")
    flags = KEYEVENTF_SCANCODE
    if up:
        flags |= KEYEVENTF_KEYUP
    if vk in _EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    event = INPUT(type=INPUT_KEYBOARD)
    event.u.ki = KEYBDINPUT(0, scan, flags, 0, 0)
    if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) != 1:
        raise OSError("Windows a refusé l'envoi de la touche (jeu lancé en administrateur ? "
                      "lance alors Loopix en administrateur).")


def send_key_combo(tokens, hold=DEFAULT_HOLD_S, stop=None):
    """Appuie sur la touche (ou combinaison), la maintient `hold` secondes, puis la relâche.

    Une touche enfoncée est toujours relâchée, même en cas d'erreur ou d'arrêt demandé.
    `stop` : un threading.Event, pour qu'un arrêt interrompe l'attente.
    """
    vks = []
    for t in tokens:
        vk = vk_for_token(t)
        if vk is None:
            raise ValueError(f"La touche « {t} » ne peut pas être envoyée en mode compatible jeux.")
        vks.append(vk)
    pressed = []
    try:
        for vk in vks:
            _send_scancode(vk, False)
            pressed.append(vk)
        if stop is not None:
            stop.wait(hold)
        else:
            import time
            time.sleep(hold)
    finally:
        for vk in reversed(pressed):  # on relâche tout ce qui a été enfoncé, même si l'une des étapes échoue
            try:
                _send_scancode(vk, True)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Mode « brièvement devant » : on passe la fenêtre au premier plan, on envoie, on rend la main.
# Règle absolue : on ne tape JAMAIS dans une fenêtre dont on n'a pas vérifié qu'elle est devant.
# ---------------------------------------------------------------------------
FOREGROUND_WAIT_S = 1.0   # temps laissé à Windows pour changer la fenêtre active
ALT_WAIT_S = 0.5


def get_foreground_hwnd():
    return int(user32.GetForegroundWindow() or 0) if SUPPORTED else 0


def is_minimized(hwnd):
    return bool(SUPPORTED and user32.IsIconic(hwnd))


def minimize(hwnd):
    user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE


def idle_seconds():
    """Depuis combien de secondes tu n'as ni tapé ni bougé la souris. 0 en cas de doute (= on n'interrompt pas)."""
    if not SUPPORTED:
        return 0.0
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return ((kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0


def _wait_foreground(hwnd, seconds):
    import time
    end = time.time() + seconds
    while True:
        if get_foreground_hwnd() == int(hwnd):
            return True
        if time.time() >= end:
            return False
        time.sleep(0.02)


def force_foreground(hwnd):
    """Met la fenêtre devant, malgré le verrou de Windows, puis VÉRIFIE qu'elle y est. Renvoie True/False."""
    hwnd = int(hwnd)
    if get_foreground_hwnd() == hwnd:
        return True
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    current = kernel32.GetCurrentThreadId()
    front = user32.GetForegroundWindow()
    front_thread = user32.GetWindowThreadProcessId(front, None) if front else 0
    attached = False
    try:
        if front_thread and front_thread != current:
            # En partageant la file de saisie de la fenêtre active, Windows nous autorise à changer de fenêtre.
            attached = bool(user32.AttachThreadInput(current, front_thread, True))
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(current, front_thread, False)
    if _wait_foreground(hwnd, FOREGROUND_WAIT_S):
        return True
    # 2e tentative : un appui sur Alt débloque le changement de fenêtre.
    try:
        _send_scancode(0x12, False)
        _send_scancode(0x12, True)
    except OSError:
        return False
    user32.SetForegroundWindow(hwnd)
    return _wait_foreground(hwnd, ALT_WAIT_S)


INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000


def mouse_move_absolute_delta(dx, dy):
    """Déplace la souris de (dx, dy) en lui donnant une position d'écran (et non un déplacement relatif).

    Une autre façon d'envoyer la souris : certains jeux réagissent à l'une et pas à l'autre.
    """
    point = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        raise OSError("Position de la souris introuvable.")
    width, height = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    x = min(max(point.x + int(dx), 0), max(width - 1, 0))
    y = min(max(point.y + int(dy), 0), max(height - 1, 0))
    nx = int(x * 65535 / max(width - 1, 1))   # coordonnées normalisées de 0 à 65535
    ny = int(y * 65535 / max(height - 1, 1))
    event = INPUT(type=INPUT_MOUSE)
    event.u.mi = MOUSEINPUT(nx, ny, 0, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, 0, 0)
    if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) != 1:
        raise OSError("Windows a refusé le mouvement de souris (jeu lancé en administrateur ? "
                      "lance alors Loopix en administrateur).")


def mouse_move_relative(dx, dy):
    """Déplace la souris de (dx, dy) pixels par rapport à sa position, comme un vrai mouvement.

    C'est ce que lisent les jeux pour la caméra : un déplacement relatif, pas une position d'écran.
    """
    event = INPUT(type=INPUT_MOUSE)
    event.u.mi = MOUSEINPUT(int(dx), int(dy), 0, MOUSEEVENTF_MOVE, 0, 0)
    if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) != 1:
        raise OSError("Windows a refusé le mouvement de souris (jeu lancé en administrateur ? "
                      "lance alors Loopix en administrateur).")


def key_event(token, up):
    """Enfonce (up=False) ou relâche (up=True) UNE touche, par son code matériel."""
    vk = vk_for_token(token)
    if vk is None:
        raise ValueError(f"La touche « {token} » ne peut pas être envoyée en mode compatible jeux.")
    _send_scancode(vk, up)


def key_up(vks):
    """Relâche des touches enfoncées par key_down (dans l'ordre inverse). Ne lève jamais d'erreur."""
    for vk in reversed(list(vks)):
        try:
            _send_scancode(vk, True)
        except OSError:
            pass


def key_down(tokens):
    """Enfonce la touche (ou combinaison) et la GARDE enfoncée. Renvoie les codes à passer à key_up."""
    vks = []
    for t in tokens:
        vk = vk_for_token(t)
        if vk is None:
            raise ValueError(f"La touche « {t} » ne peut pas être envoyée en mode compatible jeux.")
        vks.append(vk)
    pressed = []
    try:
        for vk in vks:
            _send_scancode(vk, False)
            pressed.append(vk)
    except Exception:
        key_up(pressed)  # jamais de touche à moitié enfoncée
        raise
    return pressed


WM_ACTIVATE, WM_SETFOCUS = 0x0006, 0x0007
KEY_METHODS = ("key", "key+char", "char", "activate+key+char")
DEFAULT_KEY_METHOD = "key"  # une touche seule suffit : « key+char » écrivait en double (aabb)


def post_key(hwnd, tokens, method=DEFAULT_KEY_METHOD):
    """Envoie une touche (ou combinaison) directement dans la fenêtre. Renvoie la cible.

    Méthodes (les programmes n'en acceptent pas tous la même) :
      key               : touche enfoncée puis relâchée, sans caractère
      key+char          : touche enfoncée, caractère, touche relâchée
      char              : le caractère seul
      activate+key+char : la fenêtre est d'abord « activée », puis key+char
    """
    if method not in KEY_METHODS:
        raise ValueError("Méthode d'envoi inconnue.")
    vks = []
    for t in tokens:
        vk = vk_for_token(t)
        if vk is None:
            raise ValueError(f"La touche « {t} » ne peut pas être envoyée en arrière-plan.")
        vks.append(vk)

    def params(vk, up):
        return key_lparam(user32.MapVirtualKeyW(vk, 0), up=up, extended=vk in _EXTENDED_VKS)

    target = find_input_target(hwnd)
    char = char_for_tokens(tokens)
    if method == "char" and not char:
        raise ValueError("Cette touche n'écrit aucun caractère : impossible de l'envoyer seule.")
    if method == "activate+key+char":
        _post(hwnd, WM_ACTIVATE, 1, 0)  # WA_ACTIVE
        _post(target, WM_SETFOCUS, 0, 0)
    if method != "char":
        for vk in vks:
            _post(target, WM_KEYDOWN, vk, params(vk, False))
    if char and method != "key":
        _post(target, WM_CHAR, ord(char), params(vks[-1], False))
    if method != "char":
        for vk in reversed(vks):
            _post(target, WM_KEYUP, vk, params(vk, True))
    return _describe(hwnd, target)


def window_title(hwnd):
    return _title(hwnd) if SUPPORTED else ""


def bring_to_front(hwnd):
    """Amène la fenêtre devant pour que l'utilisateur voie laquelle est visée.

    Renvoie "front" si elle est passée au premier plan, "flash" si Windows l'a refusé
    (la fenêtre clignote alors dans la barre des tâches).
    """
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    if user32.SetForegroundWindow(hwnd):
        return "front"
    user32.FlashWindow(hwnd, True)
    return "flash"


def prime(hwnd):
    """« Active » la fenêtre et sa zone de saisie, sans la mettre au premier plan.

    Certaines applications modernes (nouveau Bloc-notes de Windows 11) ignorent les touches
    tant qu'elles ne se croient pas actives.
    """
    target = find_input_target(hwnd)
    _post(hwnd, WM_ACTIVATE, 1, 0)  # WA_ACTIVE
    _post(target, WM_SETFOCUS, 0, 0)


def test_send(hwnd, pause=0.35):
    """Envoie une lettre différente par méthode, pour voir laquelle la fenêtre accepte.

    a = key, b = key+char, c = char, d = activate+key+char.
    Renvoie (description de la cible, [(lettre, méthode), ...]).
    """
    import time
    plan = list(zip("abcd", KEY_METHODS))
    info = None
    prime(hwnd)
    time.sleep(0.3)
    for letter, method in plan:
        info = post_key(hwnd, [letter], method)
        time.sleep(pause)
    return info, plan

"""Enregistrement de la souris « brute » (Raw Input de Windows).

Les jeux (la caméra de Roblox, par exemple) lisent de combien la souris a bougé, pas où est le
curseur. Pour enregistrer un tracé qui refait tourner la caméra, il faut donc ces mouvements
relatifs. Raw Input les donne même quand le jeu bloque le curseur sur place.

Les fonctions de lecture (parse_raw_mouse, dispatch, ...) sont indépendantes de Windows et testables.
"""
import ctypes
import struct
import sys
import threading

SUPPORTED = sys.platform == "win32"

WM_INPUT = 0x00FF
WM_QUIT = 0x0012
RID_INPUT = 0x10000003
RIM_TYPEMOUSE = 0
RIDEV_INPUTSINK = 0x00000100   # reçoit la souris même quand Loopix n'est pas la fenêtre active
RIDEV_REMOVE = 0x00000001
MOUSE_MOVE_ABSOLUTE = 0x0001
HWND_MESSAGE = -3

# Boutons : (bit, état, bouton)
_BUTTON_BITS = [
    (0x0001, "down", "left"), (0x0002, "up", "left"),
    (0x0004, "down", "right"), (0x0008, "up", "right"),
    (0x0010, "down", "middle"), (0x0020, "up", "middle"),
]

# RAWINPUTHEADER : dwType, dwSize, hDevice, wParam ; RAWMOUSE : 24 octets.
_HEADER = "<IIQQ" if struct.calcsize("P") == 8 else "<IIII"
HEADER_SIZE = struct.calcsize(_HEADER)
_MOUSE = "<HxxHHIiiI"   # usFlags, (remplissage), usButtonFlags, usButtonData, ulRawButtons, lLastX, lLastY, ulExtraInformation
MOUSE_SIZE = struct.calcsize(_MOUSE)


def parse_raw_mouse(buf):
    """Contenu d'un RAWINPUT -> (drapeaux, boutons, dx, dy), ou None si ce n'est pas la souris."""
    if len(buf) < HEADER_SIZE + MOUSE_SIZE:
        return None
    if struct.unpack_from("<I", buf, 0)[0] != RIM_TYPEMOUSE:
        return None
    flags, button_flags, _data, _raw, dx, dy, _extra = struct.unpack_from(_MOUSE, buf, HEADER_SIZE)
    return flags, button_flags, dx, dy


def decode_buttons(button_flags):
    """Drapeaux de boutons -> [("down"|"up", "left"|"right"|"middle"), ...]."""
    return [(state, name) for bit, state, name in _BUTTON_BITS if button_flags & bit]


def dispatch(buf, callback, state):
    """Traite un RAWINPUT : appelle callback(dx, dy, boutons) s'il y a du mouvement ou un bouton.

    `state` garde la dernière position absolue (certains appareils, comme le bureau à distance,
    donnent des positions absolues : on les convertit en déplacements).
    """
    parsed = parse_raw_mouse(buf)
    if parsed is None:
        return
    flags, button_flags, dx, dy = parsed
    if flags & MOUSE_MOVE_ABSOLUTE:
        last = state.get("abs")
        state["abs"] = (dx, dy)
        dx, dy = (0, 0) if last is None else (dx - last[0], dy - last[1])
    buttons = decode_buttons(button_flags)
    if dx or dy or buttons:
        callback(dx, dy, buttons)


def read_raw_input(user32, lparam):
    """Lit le RAWINPUT d'un message WM_INPUT (en deux temps : taille, puis contenu)."""
    size = ctypes.c_uint(0)
    user32.GetRawInputData(lparam, RID_INPUT, None, ctypes.byref(size), HEADER_SIZE)
    if not size.value:
        return None
    buf = ctypes.create_string_buffer(size.value)
    got = user32.GetRawInputData(lparam, RID_INPUT, buf, ctypes.byref(size), HEADER_SIZE)
    if got in (0, 0xFFFFFFFF):
        return None
    return buf.raw[:size.value]


class RawMouse:
    """Écoute la souris brute dans un fil dédié (Windows seulement)."""

    def __init__(self, callback):
        self._callback = callback
        self._state = {}
        self._thread = None
        self._thread_id = None
        self._ready = threading.Event()
        self._error = None

    def start(self, timeout=3.0):
        if not SUPPORTED:
            raise OSError("Le mode caméra n'existe que sous Windows.")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            raise OSError("Windows n'a pas répondu pour enregistrer la souris.")
        if self._error:
            raise OSError(f"Impossible d'enregistrer la souris en mode caméra : {self._error}")

    def stop(self):
        if self._thread is not None and self._thread_id:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread.join(timeout=2)
        self._thread = None

    def _run(self):  # pragma: no cover - nécessite Windows
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", ctypes.c_void_p), ("hIcon", ctypes.c_void_p),
                        ("hCursor", ctypes.c_void_p), ("hbrBackground", ctypes.c_void_p),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

        class RAWINPUTDEVICE(ctypes.Structure):
            _fields_ = [("usUsagePage", ctypes.c_uint16), ("usUsage", ctypes.c_uint16),
                        ("dwFlags", ctypes.c_uint32), ("hwndTarget", ctypes.c_void_p)]

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = LRESULT
        user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
        user32.RegisterClassW.restype = wintypes.ATOM
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                           wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]
        user32.RegisterRawInputDevices.restype = wintypes.BOOL
        user32.GetRawInputData.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p,
                                           ctypes.POINTER(wintypes.UINT), wintypes.UINT]
        user32.GetRawInputData.restype = wintypes.UINT
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        user32.GetMessageW.restype = ctypes.c_int
        user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT,
                                        wintypes.UINT, wintypes.UINT]
        user32.PeekMessageW.restype = wintypes.BOOL
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.DispatchMessageW.restype = LRESULT
        user32.DestroyWindow.argtypes = [wintypes.HWND]
        user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p]
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = ctypes.c_void_p

        def on_message(hwnd, msg, wparam, lparam):
            if msg == WM_INPUT:
                try:
                    buf = read_raw_input(user32, lparam)
                    if buf:
                        dispatch(buf, self._callback, self._state)
                except Exception:
                    pass  # un message illisible ne doit jamais arrêter l'enregistrement
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        proc = WNDPROC(on_message)  # gardé en vie pendant toute l'écoute
        name = f"LoopixRawInput{id(self)}"
        hinst = kernel32.GetModuleHandleW(None)
        hwnd = None
        registered = False
        try:
            cls = WNDCLASSW()
            cls.lpfnWndProc = proc
            cls.hInstance = hinst
            cls.lpszClassName = name
            if not user32.RegisterClassW(ctypes.byref(cls)):
                raise OSError("fenêtre d'écoute impossible à créer")
            registered = True
            hwnd = user32.CreateWindowExW(0, name, "Loopix", 0, 0, 0, 0, 0, HWND_MESSAGE, None, hinst, None)
            if not hwnd:
                raise OSError("fenêtre d'écoute impossible à créer")
            device = RAWINPUTDEVICE(0x01, 0x02, RIDEV_INPUTSINK, hwnd)  # souris
            if not user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device)):
                raise OSError("Windows refuse l'écoute de la souris")
            msg = wintypes.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # crée la file de messages du fil
            self._thread_id = kernel32.GetCurrentThreadId()
            self._ready.set()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as err:
            self._error = str(err)
            self._ready.set()
        finally:
            try:
                if hwnd:
                    off = RAWINPUTDEVICE(0x01, 0x02, RIDEV_REMOVE, None)
                    user32.RegisterRawInputDevices(ctypes.byref(off), 1, ctypes.sizeof(off))
                    user32.DestroyWindow(hwnd)
                if registered:
                    user32.UnregisterClassW(name, hinst)
            except Exception:
                pass


def start_recorder(callback):
    """Démarre l'écoute de la souris brute. Renvoie un objet avec .stop(). Lève OSError si impossible."""
    recorder = RawMouse(callback)
    recorder.start()
    return recorder

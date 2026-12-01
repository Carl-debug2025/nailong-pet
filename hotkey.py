import ctypes
from ctypes import wintypes
from typing import Callable, Optional, Tuple

from PyQt5.QtCore import QAbstractNativeEventFilter, Qt

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MODIFIER_MAP = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "meta": MOD_WIN,
}

_SPECIAL_VK = {
    "space": 0x20,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "insert": 0x2D,
    "ins": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pgup": 0x21,
    "pagedown": 0x22,
    "pgdn": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "`": 0xC0,
    "-": 0xBD,
    "=": 0xBB,
    "[": 0xDB,
    "]": 0xDD,
    "\\": 0xDC,
    ";": 0xBA,
    "'": 0xDE,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
}
for _i in range(1, 25):
    _SPECIAL_VK[f"f{_i}"] = 0x6F + _i

_QT_KEY_NAMES = {
    Qt.Key_Space: "Space",
    Qt.Key_Tab: "Tab",
    Qt.Key_Return: "Enter",
    Qt.Key_Enter: "Enter",
    Qt.Key_Escape: "Esc",
    Qt.Key_Backspace: "Backspace",
    Qt.Key_Delete: "Delete",
    Qt.Key_Insert: "Insert",
    Qt.Key_Home: "Home",
    Qt.Key_End: "End",
    Qt.Key_PageUp: "PageUp",
    Qt.Key_PageDown: "PageDown",
    Qt.Key_Up: "Up",
    Qt.Key_Down: "Down",
    Qt.Key_Left: "Left",
    Qt.Key_Right: "Right",
    Qt.Key_QuoteLeft: "`",
    Qt.Key_Minus: "-",
    Qt.Key_Equal: "=",
    Qt.Key_BracketLeft: "[",
    Qt.Key_BracketRight: "]",
    Qt.Key_Backslash: "\\",
    Qt.Key_Semicolon: ";",
    Qt.Key_Apostrophe: "'",
    Qt.Key_Comma: ",",
    Qt.Key_Period: ".",
    Qt.Key_Slash: "/",
}
for _i in range(1, 25):
    _QT_KEY_NAMES[getattr(Qt, f"Key_F{_i}")] = f"F{_i}"


def parse_hotkey(hotkey_str: str) -> Tuple[int, int]:
    """Parse a string like 'Ctrl+Alt+C' into (modifiers, vk_code)."""
    parts = [p.strip() for p in hotkey_str.split("+") if p.strip()]
    if not parts:
        raise ValueError("快捷键不能为空")

    modifiers = 0
    vk_code: Optional[int] = None

    for part in parts:
        low = part.lower()
        if low in _MODIFIER_MAP:
            modifiers |= _MODIFIER_MAP[low]
        else:
            if vk_code is not None:
                raise ValueError(f"快捷键包含多个主键：{hotkey_str}")
            if low in _SPECIAL_VK:
                vk_code = _SPECIAL_VK[low]
            elif len(part) == 1 and part.isalnum():
                vk_code = ord(part.upper())
            else:
                raise ValueError(f"不支持的按键：{part}")

    if vk_code is None:
        raise ValueError("快捷键必须包含一个主键（例如字母、数字或 F1-F12）")

    return modifiers, vk_code


def qt_key_event_to_hotkey(key: int, modifiers: Qt.KeyboardModifiers) -> Optional[str]:
    """Convert a Qt key press event into a normalized hotkey string."""
    if key in (
        Qt.Key_Control,
        Qt.Key_Shift,
        Qt.Key_Alt,
        Qt.Key_Meta,
        Qt.Key_AltGr,
        Qt.Key_unknown,
    ):
        return None

    key_name: Optional[str] = None
    if Qt.Key_A <= key <= Qt.Key_Z:
        key_name = chr(key)
    elif Qt.Key_0 <= key <= Qt.Key_9:
        key_name = chr(key)
    elif key in _QT_KEY_NAMES:
        key_name = _QT_KEY_NAMES[key]

    if not key_name:
        return None

    parts = []
    if modifiers & Qt.ControlModifier:
        parts.append("Ctrl")
    if modifiers & Qt.AltModifier:
        parts.append("Alt")
    if modifiers & Qt.ShiftModifier:
        parts.append("Shift")
    if modifiers & Qt.MetaModifier:
        parts.append("Win")
    parts.append(key_name)
    return "+".join(parts)


class GlobalHotkeyManager(QAbstractNativeEventFilter):
    """Windows global hotkey manager backed by RegisterHotKey."""

    def __init__(self, callback: Callable[[], None], hotkey_id: int = 1) -> None:
        super().__init__()
        self._callback = callback
        self._hotkey_id = hotkey_id
        self._registered = False
        self._current_hotkey: Optional[str] = None
        self._user32 = ctypes.windll.user32

    @property
    def current_hotkey(self) -> Optional[str]:
        return self._current_hotkey

    def register(self, hotkey_str: str) -> Tuple[bool, str]:
        try:
            modifiers, vk_code = parse_hotkey(hotkey_str)
        except ValueError as exc:
            return False, str(exc)

        prev_hotkey = self._current_hotkey
        if self._registered:
            self.unregister()

        ok = bool(
            self._user32.RegisterHotKey(
                None,
                self._hotkey_id,
                modifiers | MOD_NOREPEAT,
                vk_code,
            )
        )
        if ok:
            self._registered = True
            self._current_hotkey = hotkey_str
            return True, ""

        # Restore previous hotkey if re-binding failed
        if prev_hotkey:
            try:
                old_mod, old_vk = parse_hotkey(prev_hotkey)
                if self._user32.RegisterHotKey(
                    None, self._hotkey_id, old_mod | MOD_NOREPEAT, old_vk
                ):
                    self._registered = True
                    self._current_hotkey = prev_hotkey
            except ValueError:
                pass

        return False, f"无法注册快捷键 {hotkey_str}，可能已被其他程序占用"

    def unregister(self) -> None:
        if self._registered:
            self._user32.UnregisterHotKey(None, self._hotkey_id)
            self._registered = False
            self._current_hotkey = None

    def nativeEventFilter(self, eventType, message):
        if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == self._hotkey_id:
                self._callback()
                return True, 0
        return False, 0

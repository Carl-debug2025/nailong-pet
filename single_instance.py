import ctypes

ERROR_ALREADY_EXISTS = 183


class SingleInstanceLock:
    """Prevents launching multiple copies of the pet on Windows."""

    def __init__(self, name: str = "Local\\NailongPetSingleInstanceMutex") -> None:
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._handle = self._kernel32.CreateMutexW(None, False, name)
        self._already_running = ctypes.get_last_error() == ERROR_ALREADY_EXISTS

    @property
    def already_running(self) -> bool:
        return self._already_running

    def release(self) -> None:
        if self._handle:
            self._kernel32.CloseHandle(self._handle)
            self._handle = None

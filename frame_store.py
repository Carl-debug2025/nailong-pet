import mmap
import struct
from pathlib import Path
from typing import List, Optional, Tuple

from PyQt5.QtGui import QPixmap


class FrameStore:
    """Memory-mapped on-demand WebP frame loader.

    Keeps only the index table in RAM (~4 KB) and decodes a single 270x330
    frame (~0.35 MB) at a time instead of holding the full 169 MB sprite sheet.
    """

    def __init__(self, bundle_path: Path) -> None:
        if not bundle_path.exists():
            raise RuntimeError(f"找不到动画帧包：{bundle_path}")
        self._file = bundle_path.open("rb")
        self._mm: Optional[mmap.mmap] = mmap.mmap(
            self._file.fileno(), 0, access=mmap.ACCESS_READ
        )
        (self.frame_count,) = struct.unpack_from("<I", self._mm, 0)
        self._index: List[Tuple[int, int]] = []
        pos = 4
        for _ in range(self.frame_count):
            off, length = struct.unpack_from("<II", self._mm, pos)
            self._index.append((off, length))
            pos += 8

    def get_frame(self, index: int) -> QPixmap:
        if self._mm is None or self.frame_count == 0:
            return QPixmap()
        idx = max(0, min(self.frame_count - 1, index))
        off, length = self._index[idx]
        data = self._mm[off : off + length]
        pm = QPixmap()
        pm.loadFromData(data, "WEBP")
        return pm

    def close(self) -> None:
        if self._mm is not None:
            self._mm.close()
            self._mm = None
        if self._file is not None:
            self._file.close()
            self._file = None

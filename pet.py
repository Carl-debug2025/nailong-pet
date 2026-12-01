import ctypes
import random
import sys
import time
from typing import List, Optional

from PyQt5.QtCore import QPoint, Qt, QTimer, QUrl
from PyQt5.QtGui import QIcon, QMouseEvent, QPainter, QPixmap, QWheelEvent
from PyQt5.QtMultimedia import QMediaContent, QMediaPlayer
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QWidget,
)

from audio_fx import AudioFxProcessor
from autostart import is_autostart_enabled, set_autostart
from config import ASSETS_DIR, PetConfig
from frame_store import FrameStore
from hotkey import GlobalHotkeyManager
from settings_dialog import SettingsDialog
from single_instance import SingleInstanceLock

# Frame parameters from sts2-nndx (NndxVideoOverlay.cs)
FRAME_WIDTH = 270
FRAME_HEIGHT = 330
FRAME_RATE = 24.0
TOGGLE_COOLDOWN_SEC = 0.15
EDGE_SNAP_PX = 32

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020


class NailongPetWidget(QWidget):
    def __init__(self, cfg: PetConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self._is_laughing = False
        self._current_frame = 0
        self._laugh_start_time = 0.0
        self._active_speed = cfg.speed
        self._active_pitch = cfg.pitch
        self._preview_flip = cfg.flip_horizontal
        self._last_toggle_time = 0.0
        self._drag_offset: Optional[QPoint] = None
        self._dragging = False
        self._hotkey_mgr: Optional[GlobalHotkeyManager] = None

        # Load memory-mapped per-frame WebP bundle (only 1 decoded frame in RAM at a time)
        self.frames = FrameStore(ASSETS_DIR / "nndx_frames.bin")
        self._frame_count = self.frames.frame_count
        self._current_pixmap: QPixmap = self.frames.get_frame(0)
        if self._current_pixmap.isNull():
            raise RuntimeError("无法解码动画帧包中的第 0 帧")

        # Load face icons for tray easter egg (face1..face4)
        self.face_icons: List[QIcon] = []
        for idx in range(1, 5):
            fp = ASSETS_DIR / f"face{idx}.png"
            if fp.exists():
                self.face_icons.append(QIcon(str(fp)))
        icon_path = ASSETS_DIR / "icon.png"
        self.default_icon = (
            self.face_icons[0]
            if self.face_icons
            else (QIcon(str(icon_path)) if icon_path.exists() else QIcon())
        )

        # Window setup: frameless, always on top, transparent background, hidden from taskbar
        self.setWindowTitle("奶龙大笑桌宠")
        self.setWindowIcon(self.default_icon)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._apply_scale(self.cfg.scale)
        self._apply_opacity(self.cfg.idle_opacity)

        # Audio setup
        wav_path = ASSETS_DIR / "nndx.wav"
        mp3_path = ASSETS_DIR / "nndx.mp3"
        dead_wav = ASSETS_DIR / "dead.wav"
        dead_mp3 = ASSETS_DIR / "dead.mp3"

        self.audio_fx = AudioFxProcessor(wav_path)
        self._fallback_mp3 = mp3_path if mp3_path.exists() else None
        self.player = QMediaPlayer(self)

        self.sfx_player = QMediaPlayer(self)
        dead_path = dead_wav if dead_wav.exists() else (dead_mp3 if dead_mp3.exists() else None)
        if dead_path is not None:
            self.sfx_player.setMedia(QMediaContent(QUrl.fromLocalFile(str(dead_path))))

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self.player.stop)
        self._apply_audio_settings()

        # Animation timer (~60Hz tick; actual frame computed from elapsed wall time for A/V sync)
        self.anim_timer = QTimer(self)
        self.anim_timer.setInterval(16)
        self.anim_timer.timeout.connect(self._on_anim_tick)

        # Position window
        self._restore_or_default_position()

        # System tray
        self._setup_tray()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_click_through(self.cfg.click_through)

    def attach_hotkey_manager(self, mgr: GlobalHotkeyManager) -> None:
        self._hotkey_mgr = mgr

    def cleanup(self) -> None:
        self.anim_timer.stop()
        self._preview_timer.stop()
        self.player.stop()
        self.sfx_player.stop()
        self.player.setMedia(QMediaContent())
        self.sfx_player.setMedia(QMediaContent())
        self.audio_fx.cleanup()
        self.frames.close()

    def _set_frame(self, frame_idx: int) -> None:
        if frame_idx == self._current_frame and not self._current_pixmap.isNull():
            return
        self._current_frame = frame_idx
        self._current_pixmap = self.frames.get_frame(frame_idx)
        self.update()

    def _apply_scale(self, scale: float) -> None:
        scale = max(0.25, min(3.0, scale))
        w = max(68, int(round(FRAME_WIDTH * scale)))
        h = max(82, int(round(FRAME_HEIGHT * scale)))
        self.setFixedSize(w, h)
        self.update()

    def _apply_opacity(self, opacity_pct: int) -> None:
        pct = max(20, min(100, int(opacity_pct)))
        self.setWindowOpacity(pct / 100.0)

    def _apply_flip_preview(self, flipped: bool) -> None:
        self._preview_flip = flipped
        self.update()

    def _apply_click_through(self, enabled: bool) -> None:
        hwnd = int(self.winId())
        user32 = ctypes.windll.user32
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if enabled:
            new_style = ex_style | WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            new_style = ex_style & ~WS_EX_TRANSPARENT
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)

    def _apply_audio_settings(self) -> None:
        self.player.setVolume(self.cfg.volume)
        self.player.setMuted(self.cfg.muted)
        self.sfx_player.setVolume(self.cfg.volume)
        self.sfx_player.setMuted(self.cfg.muted)

    def _resolve_audio_url(self, speed: float, pitch: int) -> Optional[QUrl]:
        audio_path = self.audio_fx.get_audio_path(speed, pitch)
        if audio_path.exists():
            return QUrl.fromLocalFile(str(audio_path))
        if self._fallback_mp3 is not None:
            return QUrl.fromLocalFile(str(self._fallback_mp3))
        return None

    def _default_position(self) -> QPoint:
        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry()
        x = geo.right() - self.width() - 24
        y = geo.bottom() - self.height() - 12
        return QPoint(x, y)

    def _is_point_on_any_screen(self, pt: QPoint) -> bool:
        center = QPoint(pt.x() + self.width() // 2, pt.y() + self.height() // 2)
        for screen in QApplication.screens():
            if screen.availableGeometry().contains(center):
                return True
        return False

    def _snap_position(self, pt: QPoint) -> QPoint:
        center = QPoint(pt.x() + self.width() // 2, pt.y() + self.height() // 2)
        target_geo = QApplication.primaryScreen().availableGeometry()
        for screen in QApplication.screens():
            if screen.availableGeometry().contains(center):
                target_geo = screen.availableGeometry()
                break

        x, y = pt.x(), pt.y()
        if abs(x - target_geo.left()) <= EDGE_SNAP_PX:
            x = target_geo.left()
        elif abs((x + self.width()) - target_geo.right()) <= EDGE_SNAP_PX:
            x = target_geo.right() - self.width()

        if abs(y - target_geo.top()) <= EDGE_SNAP_PX:
            y = target_geo.top()
        elif abs((y + self.height()) - target_geo.bottom()) <= EDGE_SNAP_PX:
            y = target_geo.bottom() - self.height()

        return QPoint(x, y)

    def _restore_or_default_position(self) -> None:
        if self.cfg.pos_x is not None and self.cfg.pos_y is not None:
            saved = QPoint(self.cfg.pos_x, self.cfg.pos_y)
            if self._is_point_on_any_screen(saved):
                self.move(saved)
                return
        self.move(self._default_position())

    def reset_position(self) -> None:
        pos = self._default_position()
        self.move(pos)
        self.cfg.pos_x = pos.x()
        self.cfg.pos_y = pos.y()
        self.cfg.save()
        if not self.isVisible():
            self.show()
        self.raise_()

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.default_icon, self)

        self.tray_menu = QMenu()
        self.act_toggle = QAction(self)
        self.act_toggle.triggered.connect(self.toggle_laugh)
        self.tray_menu.addAction(self.act_toggle)

        # Quick scale submenu
        scale_menu = self.tray_menu.addMenu("调整模型大小")
        for label, val in [
            ("小 (50%)", 0.5),
            ("中 (85%)", 0.85),
            ("标准 (100%)", 1.0),
            ("大 (125%)", 1.25),
            ("超大 (180%)", 1.8),
            ("巨大 (250%)", 2.5),
        ]:
            act = QAction(label, self)
            act.triggered.connect(lambda _checked, s=val: self.set_scale_and_save(s))
            scale_menu.addAction(act)

        # Quick toggles submenu
        quick_menu = self.tray_menu.addMenu("快捷开关")

        self.act_flip = QAction("水平镜像翻转", self)
        self.act_flip.setCheckable(True)
        self.act_flip.triggered.connect(self._toggle_flip_from_menu)
        quick_menu.addAction(self.act_flip)

        self.act_click_through = QAction("鼠标穿透（防误触）", self)
        self.act_click_through.setCheckable(True)
        self.act_click_through.triggered.connect(self._toggle_click_through_from_menu)
        quick_menu.addAction(self.act_click_through)

        self.act_lock_pos = QAction("锁定位置与大小", self)
        self.act_lock_pos.setCheckable(True)
        self.act_lock_pos.triggered.connect(self._toggle_lock_pos_from_menu)
        quick_menu.addAction(self.act_lock_pos)

        quick_menu.addSeparator()

        self.act_random_voice = QAction("随机变声盲盒", self)
        self.act_random_voice.setCheckable(True)
        self.act_random_voice.triggered.connect(self._toggle_random_voice_from_menu)
        quick_menu.addAction(self.act_random_voice)

        self.act_loop = QAction("自动循环大笑", self)
        self.act_loop.setCheckable(True)
        self.act_loop.triggered.connect(self._toggle_loop_from_menu)
        quick_menu.addAction(self.act_loop)

        self.act_autostart = QAction("开机自动启动", self)
        self.act_autostart.setCheckable(True)
        self.act_autostart.triggered.connect(self._toggle_autostart_from_menu)
        quick_menu.addAction(self.act_autostart)

        self.tray_menu.addSeparator()

        self.act_settings = QAction("设置（快捷键 / 外观 / 语调速度）...", self)
        self.act_settings.triggered.connect(self.open_settings)
        self.tray_menu.addAction(self.act_settings)

        self.act_reset_pos = QAction("重置位置到右下角", self)
        self.act_reset_pos.triggered.connect(self.reset_position)
        self.tray_menu.addAction(self.act_reset_pos)

        self.tray_menu.addSeparator()
        self.act_quit = QAction("退出", self)
        self.act_quit.triggered.connect(QApplication.instance().quit)
        self.tray_menu.addAction(self.act_quit)

        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self._refresh_menu_labels()
        self.tray.show()

    def _refresh_menu_labels(self) -> None:
        action_text = "停止大笑" if self._is_laughing else "触发奶龙大笑"
        self.act_toggle.setText(f"{action_text} ({self.cfg.hotkey})")
        self.act_flip.setChecked(self.cfg.flip_horizontal)
        self.act_click_through.setChecked(self.cfg.click_through)
        self.act_lock_pos.setChecked(self.cfg.lock_position)
        self.act_random_voice.setChecked(self.cfg.random_voice)
        self.act_loop.setChecked(self.cfg.loop_laugh)
        self.act_autostart.setChecked(is_autostart_enabled())

        voice_desc = (
            "随机盲盒"
            if self.cfg.random_voice
            else f"{self.cfg.speed:.2f}x / {self.cfg.pitch:+d}半音"
        )
        self.tray.setToolTip(
            f"奶龙大笑桌宠（快捷键: {self.cfg.hotkey} | 声音: {voice_desc}）"
        )

    def _toggle_flip_from_menu(self, checked: bool) -> None:
        self.cfg.flip_horizontal = checked
        self._preview_flip = checked
        self.cfg.save()
        self.update()
        self._refresh_menu_labels()

    def _toggle_click_through_from_menu(self, checked: bool) -> None:
        self.cfg.click_through = checked
        self._apply_click_through(checked)
        self.cfg.save()
        self._refresh_menu_labels()
        if checked:
            self.tray.showMessage(
                "已开启鼠标穿透",
                "点击奶龙会直接穿透到底层窗口。如需关闭，请右键右下角托盘图标 -> 快捷开关。",
                QSystemTrayIcon.Information,
                2500,
            )

    def _toggle_lock_pos_from_menu(self, checked: bool) -> None:
        self.cfg.lock_position = checked
        self.cfg.save()
        self._refresh_menu_labels()

    def _toggle_random_voice_from_menu(self, checked: bool) -> None:
        self.cfg.random_voice = checked
        self.cfg.save()
        self._refresh_menu_labels()

    def _toggle_loop_from_menu(self, checked: bool) -> None:
        self.cfg.loop_laugh = checked
        self.cfg.save()
        self._refresh_menu_labels()

    def _toggle_autostart_from_menu(self, checked: bool) -> None:
        ok, err = set_autostart(checked)
        if not ok:
            QMessageBox.warning(self, "开机自启动设置失败", err)
        self.cfg.auto_start = is_autostart_enabled()
        self.cfg.save()
        self._refresh_menu_labels()

    def set_scale_and_save(self, scale: float) -> None:
        self.cfg.scale = round(max(0.25, min(3.0, scale)), 2)
        self._apply_scale(self.cfg.scale)
        self.cfg.save()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            if not self.isVisible():
                self.show()
            self.raise_()
        elif reason == QSystemTrayIcon.DoubleClick:
            self.toggle_laugh()

    def toggle_laugh(self) -> None:
        now = time.perf_counter()
        if now - self._last_toggle_time < TOGGLE_COOLDOWN_SEC:
            return
        self._last_toggle_time = now

        if self._is_laughing:
            self.stop_laugh(interrupted=True)
        else:
            self.start_laugh()

    def start_laugh(self) -> None:
        self._preview_timer.stop()
        self.sfx_player.stop()
        self._is_laughing = True
        self._current_frame = 0

        if self.cfg.random_voice:
            self._active_speed = round(random.uniform(0.75, 1.65), 2)
            self._active_pitch = random.randint(-7, 8)
        else:
            self._active_speed = self.cfg.speed
            self._active_pitch = self.cfg.pitch

        if not self.isVisible():
            self.show()
        self._apply_opacity(100)
        self.raise_()

        # Randomize tray face icon during laugh
        if self.face_icons:
            self.tray.setIcon(random.choice(self.face_icons))

        url = self._resolve_audio_url(self._active_speed, self._active_pitch)
        self.player.stop()
        if url is not None:
            self.player.setMedia(QMediaContent(url))
            self.player.setPosition(0)
            self._apply_audio_settings()
            self.player.play()

        self._laugh_start_time = time.perf_counter()
        self._set_frame(0)
        self.anim_timer.start()
        self._refresh_menu_labels()
        self.update()

    def stop_laugh(self, interrupted: bool = False) -> None:
        was_laughing = self._is_laughing
        self._is_laughing = False
        self.anim_timer.stop()
        self.player.stop()
        self._set_frame(0)
        self.tray.setIcon(self.default_icon)
        self._apply_opacity(self.cfg.idle_opacity)
        self._refresh_menu_labels()

        if was_laughing and interrupted and self.cfg.interrupt_sfx and not self.cfg.muted:
            self.sfx_player.stop()
            self.sfx_player.setPosition(0)
            self.sfx_player.play()

        if self.cfg.hide_when_idle:
            self.hide()
        else:
            self.update()

    def _on_anim_tick(self) -> None:
        if not self._is_laughing:
            self.anim_timer.stop()
            return

        elapsed = time.perf_counter() - self._laugh_start_time
        frame = int(elapsed * FRAME_RATE * self._active_speed)
        if frame >= self._frame_count:
            if self.cfg.loop_laugh:
                self.start_laugh()
            else:
                self.stop_laugh(interrupted=False)
            return

        if frame != self._current_frame:
            self._set_frame(frame)

    def _preview_audio(self, speed: float, pitch: int, volume: int, muted: bool) -> None:
        self._preview_timer.stop()
        url = self._resolve_audio_url(speed, pitch)
        self.player.stop()
        if url is None:
            return
        self.player.setMedia(QMediaContent(url))
        self.player.setPosition(0)
        self.player.setVolume(volume)
        self.player.setMuted(muted)
        self.player.play()
        self._preview_timer.start(2800)

    def paintEvent(self, event) -> None:
        if self._current_pixmap.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        if self._preview_flip:
            painter.translate(self.width(), 0)
            painter.scale(-1, 1)

        painter.drawPixmap(self.rect(), self._current_pixmap)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            if not self.cfg.lock_position:
                self._dragging = True
                self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
        elif event.button() == Qt.RightButton:
            self._show_context_menu(event.globalPos())
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and self._drag_offset is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPos() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            self._drag_offset = None
            pos = self.pos()
            if self.cfg.snap_to_edge:
                pos = self._snap_position(pos)
                self.move(pos)
            self.cfg.pos_x = pos.x()
            self.cfg.pos_y = pos.y()
            self.cfg.save()
            event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.toggle_laugh()
            event.accept()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self.cfg.lock_position:
            event.accept()
            return
        delta = 0.05 if event.angleDelta().y() > 0 else -0.05
        new_scale = round(max(0.25, min(3.0, self.cfg.scale + delta)), 2)
        if new_scale != self.cfg.scale:
            self.set_scale_and_save(new_scale)
        event.accept()

    def _show_context_menu(self, global_pos: QPoint) -> None:
        self._refresh_menu_labels()
        self.tray_menu.exec_(global_pos)

    def open_settings(self) -> None:
        old_hotkey = self.cfg.hotkey
        old_scale = self.cfg.scale
        old_opacity = self.cfg.idle_opacity
        old_flip = self.cfg.flip_horizontal
        was_visible = self.isVisible()

        if self._hotkey_mgr:
            self._hotkey_mgr.unregister()

        if not was_visible:
            self.show()

        dlg = SettingsDialog(
            self.cfg,
            autostart_checked=is_autostart_enabled(),
            on_scale_preview=self._apply_scale,
            on_opacity_preview=self._apply_opacity,
            on_flip_preview=self._apply_flip_preview,
            on_audio_preview=self._preview_audio,
            parent=self,
        )
        accepted = dlg.exec_() == SettingsDialog.Accepted
        self._preview_timer.stop()
        if not self._is_laughing:
            self.player.stop()

        if not accepted:
            self._apply_scale(old_scale)
            self._apply_opacity(100 if self._is_laughing else old_opacity)
            self._apply_flip_preview(old_flip)
            if not was_visible and not self._is_laughing:
                self.hide()
            if self._hotkey_mgr:
                self._hotkey_mgr.register(old_hotkey)
            return

        vals = dlg.get_values()
        new_hotkey = vals["hotkey"] or old_hotkey

        if self._hotkey_mgr:
            ok, err = self._hotkey_mgr.register(new_hotkey)
            if not ok:
                QMessageBox.warning(self, "快捷键注册失败", err)
                self._hotkey_mgr.register(old_hotkey)
                new_hotkey = old_hotkey

        if vals["auto_start"] != is_autostart_enabled():
            as_ok, as_err = set_autostart(vals["auto_start"])
            if not as_ok:
                QMessageBox.warning(self, "开机自启动设置失败", as_err)

        click_through_changed = vals["click_through"] != self.cfg.click_through

        self.cfg.hotkey = new_hotkey
        self.cfg.volume = vals["volume"]
        self.cfg.muted = vals["muted"]
        self.cfg.scale = vals["scale"]
        self.cfg.speed = vals["speed"]
        self.cfg.pitch = vals["pitch"]
        self.cfg.idle_opacity = vals["idle_opacity"]
        self.cfg.hide_when_idle = vals["hide_when_idle"]
        self.cfg.loop_laugh = vals["loop_laugh"]
        self.cfg.auto_start = is_autostart_enabled()
        self.cfg.click_through = vals["click_through"]
        self.cfg.lock_position = vals["lock_position"]
        self.cfg.flip_horizontal = vals["flip_horizontal"]
        self.cfg.snap_to_edge = vals["snap_to_edge"]
        self.cfg.interrupt_sfx = vals["interrupt_sfx"]
        self.cfg.random_voice = vals["random_voice"]
        self._preview_flip = self.cfg.flip_horizontal
        self.cfg.save()

        self._apply_scale(self.cfg.scale)
        self._apply_opacity(100 if self._is_laughing else self.cfg.idle_opacity)
        self._apply_click_through(self.cfg.click_through)
        self._apply_audio_settings()
        self._refresh_menu_labels()
        self.update()

        if click_through_changed and self.cfg.click_through:
            self.tray.showMessage(
                "已开启鼠标穿透",
                "点击奶龙会直接穿透到底层窗口。如需关闭，请右键右下角托盘图标 -> 快捷开关。",
                QSystemTrayIcon.Information,
                2500,
            )

        if not self._is_laughing:
            if self.cfg.hide_when_idle:
                self.hide()
            else:
                self.show()


def main() -> int:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    smoke_test = "--smoke-test" in sys.argv
    instance_lock: Optional[SingleInstanceLock] = None
    if not smoke_test:
        instance_lock = SingleInstanceLock()
        if instance_lock.already_running:
            QMessageBox.information(
                None,
                "奶龙大笑桌宠",
                "奶龙大笑桌宠已经在运行中了！\n可在屏幕角落或右下角系统托盘图标找到它。",
            )
            instance_lock.release()
            return 0

    cfg = PetConfig.load()
    pet = NailongPetWidget(cfg)

    hotkey_mgr = GlobalHotkeyManager(callback=pet.toggle_laugh)
    app.installNativeEventFilter(hotkey_mgr)
    pet.attach_hotkey_manager(hotkey_mgr)

    ok, err = hotkey_mgr.register(cfg.hotkey)
    app.aboutToQuit.connect(hotkey_mgr.unregister)
    app.aboutToQuit.connect(pet.cleanup)
    if instance_lock is not None:
        app.aboutToQuit.connect(instance_lock.release)

    if smoke_test:
        # Exercise WebP sprite, click-through toggle, flip, opacity, interrupt sfx, random voice, DSP
        pet.show()
        pet._apply_click_through(True)
        pet._apply_click_through(False)
        pet._apply_opacity(60)
        pet._apply_flip_preview(True)
        pet.cfg.random_voice = True
        pet.start_laugh()
        pet.stop_laugh(interrupted=True)
        hotkey_mgr.unregister()
        pet.cleanup()
        pet.tray.hide()
        return 0 if ok else 2

    if not cfg.hide_when_idle:
        pet.show()

    if ok:
        pet.tray.showMessage(
            "奶龙大笑桌宠已启动",
            f"按下 {cfg.hotkey} 触发或停止奶龙大笑（右键奶龙或托盘图标可打开设置）",
            QSystemTrayIcon.Information,
            3000,
        )
    else:
        pet.tray.showMessage(
            "快捷键注册失败",
            f"{err}\n请右键托盘图标 -> 设置 修改快捷键",
            QSystemTrayIcon.Warning,
            4000,
        )

    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())

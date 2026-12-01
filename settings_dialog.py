from typing import Callable, Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeyEvent
from PyQt5.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from config import PetConfig
from hotkey import qt_key_event_to_hotkey


class HotkeyLineEdit(QLineEdit):
    """Input box that captures key combinations directly."""

    def __init__(self, initial_hotkey: str, parent=None) -> None:
        super().__init__(initial_hotkey, parent)
        self.setReadOnly(True)
        self.setPlaceholderText("点击此处并按下组合键...")
        self.setAlignment(Qt.AlignCenter)
        self._hotkey = initial_hotkey

    @property
    def hotkey(self) -> str:
        return self._hotkey

    def set_hotkey(self, value: str) -> None:
        self._hotkey = value
        self.setText(value)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Escape and event.modifiers() == Qt.NoModifier:
            self.clearFocus()
            return
        combo = qt_key_event_to_hotkey(event.key(), event.modifiers())
        if combo:
            self.set_hotkey(combo)
        event.accept()


class SettingsDialog(QDialog):
    def __init__(
        self,
        cfg: PetConfig,
        autostart_checked: bool,
        on_scale_preview: Optional[Callable[[float], None]] = None,
        on_opacity_preview: Optional[Callable[[int], None]] = None,
        on_flip_preview: Optional[Callable[[bool], None]] = None,
        on_audio_preview: Optional[Callable[[float, int, int, bool], None]] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("奶龙大笑桌宠 - 设置")
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setMinimumWidth(460)
        self._on_scale_preview = on_scale_preview
        self._on_opacity_preview = on_opacity_preview
        self._on_flip_preview = on_flip_preview
        self._on_audio_preview = on_audio_preview

        root = QVBoxLayout(self)
        tabs = QTabWidget(self)

        # ================= Tab 1: 常规与快捷键 =================
        tab_general = QWidget(self)
        general_form = QFormLayout(tab_general)
        general_form.setSpacing(10)

        hotkey_row = QHBoxLayout()
        self.hotkey_edit = HotkeyLineEdit(cfg.hotkey, self)
        reset_btn = QPushButton("恢复默认", self)
        reset_btn.clicked.connect(lambda: self.hotkey_edit.set_hotkey("Ctrl+Alt+C"))
        hotkey_row.addWidget(self.hotkey_edit, 1)
        hotkey_row.addWidget(reset_btn)
        general_form.addRow("触发/停止快捷键:", hotkey_row)

        tip = QLabel("点击上方输入框后直接按下组合键（推荐 Ctrl/Alt/Shift + 按键）", self)
        tip.setStyleSheet("color: #666; font-size: 11px;")
        general_form.addRow("", tip)

        self.autostart_checkbox = QCheckBox("开机自动启动", self)
        self.autostart_checkbox.setChecked(autostart_checked)
        general_form.addRow("系统启动:", self.autostart_checkbox)

        self.loop_checkbox = QCheckBox("自动循环大笑（播完自动重播，再按快捷键停止）", self)
        self.loop_checkbox.setChecked(cfg.loop_laugh)
        general_form.addRow("播放模式:", self.loop_checkbox)

        self.hide_idle_checkbox = QCheckBox("平时隐藏，仅按快捷键大笑时出现", self)
        self.hide_idle_checkbox.setChecked(cfg.hide_when_idle)
        general_form.addRow("待机显示:", self.hide_idle_checkbox)

        self.interrupt_sfx_checkbox = QCheckBox("提前打断大笑时播放原模组彩蛋音效", self)
        self.interrupt_sfx_checkbox.setChecked(cfg.interrupt_sfx)
        general_form.addRow("打断彩蛋:", self.interrupt_sfx_checkbox)

        tabs.addTab(tab_general, "常规与快捷键")

        # ================= Tab 2: 外观与交互 =================
        tab_visual = QWidget(self)
        visual_form = QFormLayout(tab_visual)
        visual_form.setSpacing(10)

        # Model scale
        scale_box = QVBoxLayout()
        scale_row = QHBoxLayout()
        self.scale_slider = QSlider(Qt.Horizontal, self)
        self.scale_slider.setRange(25, 300)
        self.scale_slider.setValue(int(round(cfg.scale * 100)))
        self.scale_label = QLabel(f"{int(round(cfg.scale * 100))}%", self)
        self.scale_label.setFixedWidth(48)
        self.scale_slider.valueChanged.connect(self._handle_scale_changed)
        scale_row.addWidget(self.scale_slider, 1)
        scale_row.addWidget(self.scale_label)
        scale_box.addLayout(scale_row)

        scale_presets = QHBoxLayout()
        for label, pct in [("小 50%", 50), ("中 85%", 85), ("大 125%", 125), ("超大 180%", 180)]:
            btn = QPushButton(label, self)
            btn.clicked.connect(lambda _checked, v=pct: self.scale_slider.setValue(v))
            scale_presets.addWidget(btn)
        scale_box.addLayout(scale_presets)
        visual_form.addRow("模型大小:", scale_box)

        # Idle opacity
        op_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Horizontal, self)
        self.opacity_slider.setRange(20, 100)
        self.opacity_slider.setValue(cfg.idle_opacity)
        self.opacity_label = QLabel(f"{cfg.idle_opacity}%", self)
        self.opacity_label.setFixedWidth(48)
        self.opacity_slider.valueChanged.connect(self._handle_opacity_changed)
        op_row.addWidget(self.opacity_slider, 1)
        op_row.addWidget(self.opacity_label)
        visual_form.addRow("待机透明度:", op_row)

        op_tip = QLabel("待机时使用此透明度，开始大笑时自动恢复 100% 不透明", self)
        op_tip.setStyleSheet("color: #666; font-size: 11px;")
        visual_form.addRow("", op_tip)

        self.flip_checkbox = QCheckBox("水平镜像翻转（切换奶龙朝向）", self)
        self.flip_checkbox.setChecked(cfg.flip_horizontal)
        self.flip_checkbox.toggled.connect(self._handle_flip_changed)
        visual_form.addRow("朝向:", self.flip_checkbox)

        self.snap_checkbox = QCheckBox("拖动到屏幕边缘时自动贴边吸附", self)
        self.snap_checkbox.setChecked(cfg.snap_to_edge)
        visual_form.addRow("贴边吸附:", self.snap_checkbox)

        self.lock_pos_checkbox = QCheckBox("锁定位置与大小（防止误拖动和滚轮误缩放）", self)
        self.lock_pos_checkbox.setChecked(cfg.lock_position)
        visual_form.addRow("防误触:", self.lock_pos_checkbox)

        self.click_through_checkbox = QCheckBox("鼠标穿透（点击直接穿透到底层窗口，需从托盘关闭）", self)
        self.click_through_checkbox.setChecked(cfg.click_through)
        visual_form.addRow("鼠标穿透:", self.click_through_checkbox)

        tabs.addTab(tab_visual, "外观与交互")

        # ================= Tab 3: 语调与速度 =================
        tab_audio = QWidget(self)
        audio_form = QFormLayout(tab_audio)
        audio_form.setSpacing(10)

        speed_row = QHBoxLayout()
        self.speed_slider = QSlider(Qt.Horizontal, self)
        self.speed_slider.setRange(50, 200)
        self.speed_slider.setSingleStep(5)
        self.speed_slider.setValue(int(round(cfg.speed * 100)))
        self.speed_label = QLabel(f"{cfg.speed:.2f}x", self)
        self.speed_label.setFixedWidth(48)
        self.speed_slider.valueChanged.connect(
            lambda v: self.speed_label.setText(f"{v / 100.0:.2f}x")
        )
        speed_row.addWidget(self.speed_slider, 1)
        speed_row.addWidget(self.speed_label)
        audio_form.addRow("播放速度:", speed_row)

        pitch_row = QHBoxLayout()
        self.pitch_slider = QSlider(Qt.Horizontal, self)
        self.pitch_slider.setRange(-12, 12)
        self.pitch_slider.setValue(cfg.pitch)
        self.pitch_label = QLabel(self._format_pitch(cfg.pitch), self)
        self.pitch_label.setFixedWidth(64)
        self.pitch_slider.valueChanged.connect(
            lambda v: self.pitch_label.setText(self._format_pitch(v))
        )
        pitch_row.addWidget(self.pitch_slider, 1)
        pitch_row.addWidget(self.pitch_label)
        audio_form.addRow("声音语调:", pitch_row)

        preset_row = QHBoxLayout()
        for label, spd, pit in [
            ("原声", 100, 0),
            ("高音奶龙", 115, 6),
            ("低音炮", 85, -6),
            ("鬼畜加速", 160, 4),
        ]:
            btn = QPushButton(label, self)
            btn.clicked.connect(
                lambda _checked, s=spd, p=pit: self._apply_voice_preset(s, p)
            )
            preset_row.addWidget(btn)
        audio_form.addRow("快捷预设:", preset_row)

        self.random_voice_checkbox = QCheckBox("随机变声盲盒（每次大笑随机语调与速度）", self)
        self.random_voice_checkbox.setChecked(cfg.random_voice)
        audio_form.addRow("盲盒模式:", self.random_voice_checkbox)

        vol_row = QHBoxLayout()
        self.volume_slider = QSlider(Qt.Horizontal, self)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(cfg.volume)
        self.volume_label = QLabel(f"{cfg.volume}%", self)
        self.volume_label.setFixedWidth(48)
        self.volume_slider.valueChanged.connect(
            lambda v: self.volume_label.setText(f"{v}%")
        )
        vol_row.addWidget(self.volume_slider, 1)
        vol_row.addWidget(self.volume_label)
        audio_form.addRow("大笑音量:", vol_row)

        bottom_audio_row = QHBoxLayout()
        self.muted_checkbox = QCheckBox("静音模式（仅播放动画）", self)
        self.muted_checkbox.setChecked(cfg.muted)
        bottom_audio_row.addWidget(self.muted_checkbox, 1)

        if self._on_audio_preview is not None:
            preview_btn = QPushButton("试听效果", self)
            preview_btn.clicked.connect(self._trigger_audio_preview)
            bottom_audio_row.addWidget(preview_btn)
        audio_form.addRow("", bottom_audio_row)

        tabs.addTab(tab_audio, "语调与速度")

        root.addWidget(tabs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self
        )
        buttons.button(QDialogButtonBox.Ok).setText("保存")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    @staticmethod
    def _format_pitch(semitones: int) -> str:
        if semitones > 0:
            return f"+{semitones} 半音"
        if semitones < 0:
            return f"{semitones} 半音"
        return "0 (原调)"

    def _handle_scale_changed(self, value: int) -> None:
        self.scale_label.setText(f"{value}%")
        if self._on_scale_preview is not None:
            self._on_scale_preview(round(value / 100.0, 2))

    def _handle_opacity_changed(self, value: int) -> None:
        self.opacity_label.setText(f"{value}%")
        if self._on_opacity_preview is not None:
            self._on_opacity_preview(value)

    def _handle_flip_changed(self, checked: bool) -> None:
        if self._on_flip_preview is not None:
            self._on_flip_preview(checked)

    def _apply_voice_preset(self, speed_pct: int, pitch_semi: int) -> None:
        self.speed_slider.setValue(speed_pct)
        self.pitch_slider.setValue(pitch_semi)

    def _trigger_audio_preview(self) -> None:
        if self._on_audio_preview is not None:
            self._on_audio_preview(
                round(self.speed_slider.value() / 100.0, 2),
                self.pitch_slider.value(),
                self.volume_slider.value(),
                self.muted_checkbox.isChecked(),
            )

    def get_values(self) -> dict:
        return {
            "hotkey": self.hotkey_edit.hotkey.strip(),
            "volume": self.volume_slider.value(),
            "muted": self.muted_checkbox.isChecked(),
            "scale": round(self.scale_slider.value() / 100.0, 2),
            "speed": round(self.speed_slider.value() / 100.0, 2),
            "pitch": self.pitch_slider.value(),
            "idle_opacity": self.opacity_slider.value(),
            "hide_when_idle": self.hide_idle_checkbox.isChecked(),
            "loop_laugh": self.loop_checkbox.isChecked(),
            "auto_start": self.autostart_checkbox.isChecked(),
            "click_through": self.click_through_checkbox.isChecked(),
            "lock_position": self.lock_pos_checkbox.isChecked(),
            "flip_horizontal": self.flip_checkbox.isChecked(),
            "snap_to_edge": self.snap_checkbox.isChecked(),
            "interrupt_sfx": self.interrupt_sfx_checkbox.isChecked(),
            "random_voice": self.random_voice_checkbox.isChecked(),
        }

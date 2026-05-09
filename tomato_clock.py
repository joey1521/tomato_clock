"""
番茄钟桌面应用 - Pomodoro Timer
基于 PySide6 的跨平台桌面番茄钟
"""

import sys
import math
import json
import os
import winsound
from datetime import datetime

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QSystemTrayIcon, QMenu, QCheckBox,
    QFrame, QGraphicsDropShadowEffect, QSpacerItem, QSizePolicy,
)
from PySide6.QtCore import Qt, QTimer, QSize, QRectF, Signal, Property
from PySide6.QtGui import (
    QPainter, QFont, QColor, QPen, QIcon, QAction, QBrush,
    QPainterPath, QPalette, QPixmap,
)

# ============================================================
# 常量配置
# ============================================================
WORK_MINUTES = 25
SHORT_BREAK_MINUTES = 5
LONG_BREAK_MINUTES = 15
POMODOROS_BEFORE_LONG_BREAK = 4

COLOR_TOMATO = QColor(220, 80, 60)
COLOR_TOMATO_LIGHT = QColor(240, 120, 100)
COLOR_TOMATO_DARK = QColor(180, 60, 40)
COLOR_GREEN = QColor(80, 180, 100)
COLOR_GREEN_LIGHT = QColor(120, 210, 140)
COLOR_BLUE = QColor(70, 130, 210)
COLOR_BLUE_LIGHT = QColor(110, 170, 240)
COLOR_BG = QColor(30, 30, 35)
COLOR_BG_CARD = QColor(42, 42, 48)
COLOR_BG_DARKER = QColor(25, 25, 30)
COLOR_TEXT = QColor(230, 230, 235)
COLOR_TEXT_DIM = QColor(160, 160, 168)
COLOR_TEXT_BRIGHT = QColor(255, 255, 255)
COLOR_BORDER = QColor(55, 55, 62)
COLOR_BUTTON_HOVER = QColor(60, 60, 68)

APP_NAME = "番茄钟"
DATA_FILE = "tomato_data.json"


# ============================================================
# 自定义圆形进度条
# ============================================================
class CircularProgress(QWidget):
    """自定义圆形进度条组件"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self._max_value = 1.0
        self._progress_color = COLOR_TOMATO
        self._bg_color = COLOR_BG_CARD
        self._track_color = QColor(55, 55, 62)
        self._text = "25:00"
        self._sub_text = ""
        self._stroke_width = 8
        self.setMinimumSize(260, 260)
        self.setMaximumSize(400, 400)

    def set_value(self, value):
        self._value = max(0.0, min(value, self._max_value))
        self.update()

    def set_max(self, max_val):
        self._max_value = max_val if max_val > 0 else 1.0
        self.update()

    def set_progress_color(self, color):
        self._progress_color = color
        self.update()

    def set_text(self, text):
        self._text = text
        self.update()

    def set_sub_text(self, text):
        self._sub_text = text
        self.update()

    def set_stroke_width(self, width):
        self._stroke_width = width
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 计算绘制区域
        side = min(self.width(), self.height())
        rect = QRectF(
            (self.width() - side) / 2,
            (self.height() - side) / 2,
            side, side
        )

        # 内边距
        margin = self._stroke_width * 1.5
        draw_rect = rect.adjusted(margin, margin, -margin, -margin)

        # 角度
        start_angle = 90 * 16  # 从顶部开始 (12点钟方向)
        span_angle = int(360.0 * (self._value / self._max_value) * 16)

        # --- 绘制背景轨道 ---
        pen = QPen()
        pen.setWidth(self._stroke_width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)

        # 轨道
        pen.setColor(self._track_color)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(draw_rect, start_angle, -360 * 16)

        # --- 绘制进度弧 ---
        if self._value > 0:
            pen.setColor(self._progress_color)
            painter.setPen(pen)
            painter.drawArc(draw_rect, start_angle, -span_angle)

        # --- 绘制内圈发光效果 ---
        inner_rect = draw_rect.adjusted(
            self._stroke_width, self._stroke_width,
            -self._stroke_width, -self._stroke_width
        )
        glow_pen = QPen(QColor(self._progress_color.red(), self._progress_color.green(),
                                self._progress_color.blue(), 20), 2)
        painter.setPen(glow_pen)
        painter.setBrush(QBrush(COLOR_BG))
        painter.drawEllipse(inner_rect)

        # --- 绘制中央文字 ---
        # 主时间文字
        font = QFont("Segoe UI", 44, QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(self._text_color_for_bg())
        text_rect = QRectF(rect.center().x() - 120, rect.center().y() - 50, 240, 70)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self._text)

        # 副标题
        if self._sub_text:
            font2 = QFont("Segoe UI", 14)
            painter.setFont(font2)
            painter.setPen(COLOR_TEXT_DIM)
            sub_rect = QRectF(rect.center().x() - 100, rect.center().y() + 18, 200, 30)
            painter.drawText(sub_rect, Qt.AlignmentFlag.AlignCenter, self._sub_text)

        painter.end()

    def _text_color_for_bg(self):
        """根据进度颜色选择对比度好的文字颜色"""
        return COLOR_TEXT_BRIGHT

    @Property(float)
    def value(self):
        return self._value

    @value.setter
    def value(self, val):
        self.set_value(val)


# ============================================================
# 番茄钟主窗口
# ============================================================
class TomatoClock(QMainWindow):
    """主窗口"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setFixedSize(360, 520)
        self.setStyleSheet(self._main_stylesheet())

        # 去除原生标题栏
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        # 数据
        self._load_data()

        # 状态变量
        self.mode = "work"  # work, short_break, long_break
        self.remaining_seconds = WORK_MINUTES * 60
        self.is_running = False
        self.completed_pomodoros = 0
        self.session_count = 0

        # UI
        self._setup_ui()
        self._setup_timer()
        self._setup_tray()

        # 拖拽
        self._drag_pos = None

        # 更新显示
        self._update_display()

    def _main_stylesheet(self):
        return """
        QWidget {
            font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
        }
        QPushButton {
            border: none;
            border-radius: 18px;
            padding: 10px 24px;
            font-size: 14px;
            font-weight: 600;
            color: #E6E6EB;
            background: #3A3A42;
        }
        QPushButton:hover {
            background: #4A4A52;
        }
        QPushButton:pressed {
            background: #32323A;
        }
        QPushButton#btnStart {
            background: #DC503C;
            color: white;
        }
        QPushButton#btnStart:hover {
            background: #EE6048;
        }
        QPushButton#btnStart:pressed {
            background: #C84634;
        }
        QPushButton#btnReset {
            background: transparent;
            border: 2px solid #4A4A52;
            color: #A0A0A8;
            font-size: 13px;
            padding: 8px 18px;
        }
        QPushButton#btnReset:hover {
            border-color: #DC503C;
            color: #DC503C;
        }
        QCheckBox {
            color: #A0A0A8;
            font-size: 12px;
            spacing: 6px;
        }
        QCheckBox::indicator {
            width: 16px;
            height: 16px;
            border-radius: 4px;
            border: 2px solid #555;
            background: transparent;
        }
        QCheckBox::indicator:checked {
            background: #DC503C;
            border-color: #DC503C;
        }
        QLabel#statusLabel {
            color: #A0A0A8;
            font-size: 13px;
            font-weight: 500;
        }
        QLabel#countLabel {
            color: #666;
            font-size: 12px;
        }
        """

    def _setup_ui(self):
        """构建UI"""
        central = QWidget()
        central.setObjectName("centralWidget")
        central.setStyleSheet("""
            #centralWidget {
                background: #1E1E23;
                border-radius: 20px;
                border: 1px solid #37373E;
            }
        """)
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # --- 顶部标题栏 (可拖拽) ---
        title_bar = QWidget()
        title_bar.setFixedHeight(48)
        title_bar.setStyleSheet("background: transparent;")
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(16, 0, 8, 0)

        title_label = QLabel("🍅 番茄钟")
        title_label.setStyleSheet("font-size: 14px; font-weight: 600; color: #E6E6EB;")

        title_layout.addWidget(title_label)
        title_layout.addStretch()

        # 置顶按钮
        self.pin_btn = QPushButton("📌")
        self.pin_btn.setFixedSize(32, 32)
        self.pin_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                font-size: 14px;
                padding: 0;
                border-radius: 16px;
            }
            QPushButton:hover { background: #3A3A42; }
        """)
        self.pin_btn.setToolTip("窗口置顶")
        self.pin_btn.clicked.connect(self._toggle_pin)

        # 最小化按钮
        min_btn = QPushButton("─")
        min_btn.setFixedSize(32, 32)
        min_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                font-size: 16px;
                color: #A0A0A8;
                padding: 0;
                border-radius: 16px;
            }
            QPushButton:hover { background: #3A3A42; color: #E6E6EB; }
        """)
        min_btn.clicked.connect(self.showMinimized)

        # 关闭按钮
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(32, 32)
        close_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                font-size: 14px;
                color: #A0A0A8;
                padding: 0;
                border-radius: 16px;
            }
            QPushButton:hover { background: #DC503C; color: white; }
        """)
        close_btn.clicked.connect(self._on_close)

        title_layout.addWidget(self.pin_btn)
        title_layout.addWidget(min_btn)
        title_layout.addWidget(close_btn)

        layout.addWidget(title_bar)

        # --- 主体内容 ---
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(30, 0, 30, 24)
        body_layout.setSpacing(0)
        body_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # 状态标签
        self.status_label = QLabel("专注时间")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body_layout.addSpacing(4)
        body_layout.addWidget(self.status_label)

        body_layout.addSpacing(8)

        # 圆形进度条
        self.progress = CircularProgress()
        self.progress.setFixedSize(280, 280)
        progress_container = QWidget()
        progress_container.setFixedHeight(290)
        progress_layout = QHBoxLayout(progress_container)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        progress_layout.addWidget(self.progress, 0, Qt.AlignmentFlag.AlignCenter)
        body_layout.addWidget(progress_container)

        body_layout.addSpacing(4)

        # 模式切换按钮
        mode_row = QWidget()
        mode_layout = QHBoxLayout(mode_row)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(8)

        self.btn_work = QPushButton("专注")
        self.btn_work.setObjectName("modeBtn")
        self.btn_work.setFixedHeight(32)
        self.btn_work.clicked.connect(lambda: self._switch_mode("work"))
        self.btn_work.setStyleSheet(self._mode_btn_style(True))

        self.btn_short_break = QPushButton("短休")
        self.btn_short_break.setObjectName("modeBtn")
        self.btn_short_break.setFixedHeight(32)
        self.btn_short_break.clicked.connect(lambda: self._switch_mode("short_break"))
        self.btn_short_break.setStyleSheet(self._mode_btn_style(False))

        self.btn_long_break = QPushButton("长休")
        self.btn_long_break.setObjectName("modeBtn")
        self.btn_long_break.setFixedHeight(32)
        self.btn_long_break.clicked.connect(lambda: self._switch_mode("long_break"))
        self.btn_long_break.setStyleSheet(self._mode_btn_style(False))

        mode_layout.addWidget(self.btn_work)
        mode_layout.addWidget(self.btn_short_break)
        mode_layout.addWidget(self.btn_long_break)
        body_layout.addWidget(mode_row)

        body_layout.addSpacing(16)

        # 控制按钮
        btn_row = QWidget()
        btn_layout = QHBoxLayout(btn_row)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(12)

        self.btn_start = QPushButton("开始")
        self.btn_start.setObjectName("btnStart")
        self.btn_start.setFixedSize(140, 44)
        self.btn_start.clicked.connect(self._toggle_start)

        self.btn_reset = QPushButton("重置")
        self.btn_reset.setObjectName("btnReset")
        self.btn_reset.setFixedSize(100, 44)
        self.btn_reset.clicked.connect(self._reset)

        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_start)
        btn_layout.addWidget(self.btn_reset)
        btn_layout.addStretch()

        body_layout.addWidget(btn_row)

        body_layout.addSpacing(12)

        # 底部统计
        self.count_label = QLabel()
        self.count_label.setObjectName("countLabel")
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body_layout.addWidget(self.count_label)

        body_layout.addStretch()
        layout.addWidget(body)

    def _mode_btn_style(self, active):
        if active:
            return """
            QPushButton {
                background: #3A3A42;
                color: #DC503C;
                font-size: 12px;
                font-weight: 600;
                border-radius: 16px;
                padding: 6px 16px;
                border: 1px solid #DC503C;
            }
            """
        return """
        QPushButton {
            background: transparent;
            color: #666;
            font-size: 12px;
            font-weight: 500;
            border-radius: 16px;
            padding: 6px 16px;
        }
        QPushButton:hover {
            background: #2A2A30;
            color: #A0A0A8;
        }
        """

    def _update_mode_buttons(self):
        active = self.mode
        self.btn_work.setStyleSheet(self._mode_btn_style(active == "work"))
        self.btn_short_break.setStyleSheet(self._mode_btn_style(active == "short_break"))
        self.btn_long_break.setStyleSheet(self._mode_btn_style(active == "long_break"))

        if active == "work":
            self.progress.set_progress_color(COLOR_TOMATO)
            self.status_label.setText("专注时间")
        elif active == "short_break":
            self.progress.set_progress_color(COLOR_GREEN)
            self.status_label.setText("短休息")
        else:
            self.progress.set_progress_color(COLOR_BLUE)
            self.status_label.setText("长休息")

    def _switch_mode(self, mode):
        if self.is_running:
            self._toggle_start()  # 先暂停
        self.mode = mode
        self.is_running = False
        self.btn_start.setText("开始")

        if mode == "work":
            self.remaining_seconds = WORK_MINUTES * 60
        elif mode == "short_break":
            self.remaining_seconds = SHORT_BREAK_MINUTES * 60
        else:
            self.remaining_seconds = LONG_BREAK_MINUTES * 60

        self._update_mode_buttons()
        self._update_display()

    def _setup_timer(self):
        self.timer = QTimer()
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._tick)

    def _setup_tray(self):
        """系统托盘"""
        self.tray_icon = QSystemTrayIcon(self)
        # 创建一个简单的图标
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QBrush(COLOR_TOMATO))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(4, 4, 56, 56)
        # 叶子
        painter.setBrush(QBrush(COLOR_GREEN))
        path = QPainterPath()
        path.moveTo(32, 8)
        path.cubicTo(40, 2, 52, 6, 48, 18)
        path.cubicTo(44, 14, 38, 12, 32, 8)
        painter.drawPath(path)
        painter.end()
        self.tray_icon.setIcon(QIcon(pixmap))
        self.tray_icon.setToolTip("番茄钟")

        # 托盘菜单
        tray_menu = QMenu()
        show_action = QAction("显示窗口", self)
        show_action.triggered.connect(self.showNormal)
        tray_menu.addAction(show_action)

        self.tray_toggle = QAction("开始", self)
        self.tray_toggle.triggered.connect(self._toggle_start)
        tray_menu.addAction(self.tray_toggle)

        tray_menu.addSeparator()

        quit_action = QAction("退出", self)
        quit_action.triggered.connect(self._quit_app)
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.showNormal()
            self.activateWindow()
            self.raise_()

    def _toggle_pin(self):
        if self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowStaysOnTopHint)
            self.pin_btn.setStyleSheet("""
                QPushButton {
                    background: transparent;
                    border: none;
                    font-size: 14px;
                    padding: 0;
                    border-radius: 16px;
                }
                QPushButton:hover { background: #3A3A42; }
            """)
        else:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
            self.pin_btn.setStyleSheet("""
                QPushButton {
                    background: #3A3A42;
                    border: none;
                    font-size: 14px;
                    padding: 0;
                    border-radius: 16px;
                }
            """)
        # 需要重新显示窗口来应用新的 flags
        self.show()

    def _toggle_start(self):
        if self.is_running:
            self.timer.stop()
            self.is_running = False
            self.btn_start.setText("继续")
            self.tray_toggle.setText("继续")
            self._update_tray_tooltip()
        else:
            self.timer.start(100)  # 100ms tick for smooth progress
            self.is_running = True
            self.btn_start.setText("暂停")
            self.tray_toggle.setText("暂停")
            self._update_tray_tooltip()

    def _reset(self):
        self.timer.stop()
        self.is_running = False
        self.btn_start.setText("开始")
        self.tray_toggle.setText("开始")

        if self.mode == "work":
            self.remaining_seconds = WORK_MINUTES * 60
        elif self.mode == "short_break":
            self.remaining_seconds = SHORT_BREAK_MINUTES * 60
        else:
            self.remaining_seconds = LONG_BREAK_MINUTES * 60

        self._update_display()
        self._update_tray_tooltip()

    def _tick(self):
        self.remaining_seconds -= 0.1
        if self.remaining_seconds <= 0:
            self.remaining_seconds = 0
            self._on_timer_complete()
        self._update_display()

    def _on_timer_complete(self):
        self.timer.stop()
        self.is_running = False
        self.btn_start.setText("开始")
        self.tray_toggle.setText("开始")

        # 通知
        self._notify()

        # 计数
        if self.mode == "work":
            self.completed_pomodoros += 1
            self.session_count += 1
            self._save_data()

            # 自动切换到休息
            if self.session_count % POMODOROS_BEFORE_LONG_BREAK == 0:
                self._switch_mode("long_break")
            else:
                self._switch_mode("short_break")
        else:
            # 休息结束自动切回专注
            self._switch_mode("work")

        self._update_display()

    def _notify(self):
        """发出通知"""
        # 声音提醒
        try:
            winsound.Beep(880, 300)
            winsound.Beep(660, 300)
            winsound.Beep(880, 500)
        except Exception:
            pass

        # 托盘气泡通知
        if self.mode == "work":
            title = "🍅 番茄钟 - 专注完成！"
            message = f"太棒了！已完成 {self.completed_pomodoros} 个番茄"
        else:
            title = "🍅 番茄钟 - 休息结束"
            message = "休息时间到，准备开始下一轮专注吧！"

        self.tray_icon.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 5000)

        # 窗口闪烁（如果窗口被最小化）
        if self.isMinimized():
            self.showNormal()
            self.activateWindow()
            self.raise_()

    def _update_display(self):
        """更新界面显示"""
        total_seconds = int(self.remaining_seconds)
        minutes = total_seconds // 60
        seconds = total_seconds % 60
        time_str = f"{minutes:02d}:{seconds:02d}"
        self.progress.set_text(time_str)

        # 进度
        if self.mode == "work":
            max_sec = WORK_MINUTES * 60
            sub = "专注中..."
        elif self.mode == "short_break":
            max_sec = SHORT_BREAK_MINUTES * 60
            sub = "休息一下~"
        else:
            max_sec = LONG_BREAK_MINUTES * 60
            sub = "长休息时间"

        if not self.is_running and self.remaining_seconds < max_sec:
            sub = "已暂停"

        self.progress.set_sub_text(sub)
        self.progress.set_max(max_sec)
        self.progress.set_value(max_sec - self.remaining_seconds)

        # 统计
        self.count_label.setText(
            f"今日完成 {self.completed_pomodoros} 个番茄 · "
            f"当前第 {self.session_count + 1} 轮"
        )

        self._update_tray_tooltip()

    def _update_tray_tooltip(self):
        total = int(self.remaining_seconds)
        m, s = total // 60, total % 60
        status = "▶" if self.is_running else "⏸"
        modes = {"work": "专注", "short_break": "短休", "long_break": "长休"}
        self.tray_icon.setToolTip(
            f"🍅 番茄钟\n{status} {modes[self.mode]} {m:02d}:{s:02d}"
        )

    def _on_close(self):
        """关闭窗口时隐藏到托盘"""
        self.hide()
        self.tray_icon.showMessage(
            "🍅 番茄钟",
            "应用已最小化到系统托盘，点击图标可恢复窗口",
            QSystemTrayIcon.MessageIcon.Information,
            2000
        )

    def _quit_app(self):
        """完全退出"""
        self._save_data()
        self.tray_icon.hide()
        QApplication.quit()

    def _load_data(self):
        """加载历史数据"""
        try:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), DATA_FILE)
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.completed_pomodoros = data.get("completed", 0)
                    self.session_count = data.get("sessions", 0)
        except Exception:
            self.completed_pomodoros = 0
            self.session_count = 0

    def _save_data(self):
        """保存历史数据"""
        try:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), DATA_FILE)
            with open(path, "w", encoding="utf-8") as f:
                json.dump({
                    "completed": self.completed_pomodoros,
                    "sessions": self.session_count,
                    "last_update": datetime.now().isoformat()
                }, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ---- 窗口拖拽 ----
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton and self._drag_pos is not None:
            delta = event.globalPosition().toPoint() - self._drag_pos
            self.move(self.pos() + delta)
            self._drag_pos = event.globalPosition().toPoint()
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        event.accept()

    def changeEvent(self, event):
        if event.type() == event.Type.WindowStateChange:
            if self.windowState() & Qt.WindowState.WindowMinimized:
                event.ignore()
                self.hide()
                return
        super().changeEvent(event)


# ============================================================
# 程序入口
# ============================================================
def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")

    # 全局暗色调色板
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(30, 30, 35))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(230, 230, 235))
    palette.setColor(QPalette.ColorRole.Base, QColor(42, 42, 48))
    palette.setColor(QPalette.ColorRole.Text, QColor(230, 230, 235))
    palette.setColor(QPalette.ColorRole.Button, QColor(58, 58, 66))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(230, 230, 235))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(220, 80, 60))
    app.setPalette(palette)

    window = TomatoClock()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

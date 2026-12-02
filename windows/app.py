"""ZUT Campus for Windows. UI-thread-only widgets; serial background networking."""
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

from PySide6.QtCore import Qt, QObject, Signal, QRunnable, QThreadPool, QTimer, QUrl, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QIcon, QColor, QPainter, QPen, QPixmap, QDesktopServices, QAction, QRadialGradient, QCursor, QLinearGradient
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QDialog, QFormLayout, QLineEdit, QComboBox, QCheckBox, QPlainTextEdit, QMessageBox,
    QColorDialog, QSystemTrayIcon, QMenu, QDialogButtonBox, QSizePolicy, QScrollArea, QLayout,
    QStyle, QStyleOptionButton)

import campus
import consent
from scheduler import Scheduler
from win_platform import ROOT, ASSETS, VERSION, REPOSITORY, startup, keychain, system_dark_mode, window_backdrop


class GlassSurface:
    """Share native composition and a translucent glow across top-level windows."""
    def prepare_glass(self):
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.glass_enabled = False
        self.dark = False
        self.glow_x, self.glow_y = 0.84, 0.08
        self.glow_time = time.monotonic()
        self.glow_timer = QTimer(self)
        self.glow_timer.setInterval(33)
        self.glow_timer.timeout.connect(self.follow_pointer)

    def follow_pointer(self):
        now = time.monotonic()
        elapsed = min(now - self.glow_time, 0.1)
        easing = 1 - math.exp(-elapsed / 0.65)
        self.glow_time = now
        if self.isMinimized():
            return
        cursor = self.mapFromGlobal(QCursor.pos())
        target_x, target_y = 0.84, 0.08
        owner = self if isinstance(self, Window) else self.window_owner()
        if owner and owner.follow_mouse and self.rect().contains(cursor):
            target_x = cursor.x() / max(1, self.width())
            target_y = cursor.y() / max(1, self.height())
        distance_x = target_x - self.glow_x
        distance_y = target_y - self.glow_y
        if abs(distance_x) + abs(distance_y) < 0.001:
            return
        self.glow_x += distance_x * easing
        self.glow_y += distance_y * easing
        self.update()

    def refresh_glass(self, dark):
        self.dark = dark
        self.glass_enabled = window_backdrop(int(self.winId()), dark)
        self.update()

    def showEvent(self, event):
        owner = self if isinstance(self, Window) else self.window_owner()
        if owner:
            self.refresh_glass(owner.dark)
            self.glow_time = time.monotonic()
            self.glow_timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.glow_timer.stop()
        super().hideEvent(event)

    def window_owner(self):
        parent = self.parentWidget()
        while parent and not isinstance(parent, Window):
            parent = parent.parentWidget()
        return parent

    def paintEvent(self, event):
        owner = self if isinstance(self, Window) else self.window_owner()
        if owner is None:
            painter = QPainter(self)
            painter.fillRect(self.rect(), self.palette().window())
            painter.end()
            return
        accent = QColor(owner.accent)
        painter = QPainter(self)
        base = QColor('#101622' if self.dark else '#F4F7FC')
        base.setAlpha(45 if self.glass_enabled else 255)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), base)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        glow = QRadialGradient(self.width() * self.glow_x, self.height() * self.glow_y,
                               max(self.width(), self.height()) * 0.82)
        accent.setAlpha(82 if self.dark else 62)
        glow.setColorAt(0, accent)
        accent.setAlpha(34 if self.dark else 26)
        glow.setColorAt(0.4, accent)
        accent.setAlpha(7 if self.dark else 5)
        glow.setColorAt(0.75, accent)
        accent.setAlpha(0)
        glow.setColorAt(1, accent)
        painter.fillRect(self.rect(), glow)
        painter.end()


class GlassDialog(GlassSurface, QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.prepare_glass()


def network_icon(color='#3182F6'):
    image = QPixmap(64, 64)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for rect, start, span in [((5, 9, 54, 54), 44*16, 92*16), ((15, 21, 34, 34), 44*16, 92*16)]:
        painter.drawArc(*rect, start, span)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(28, 44, 8, 8)
    painter.end()
    return QIcon(image)


class Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class Task(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn, self.signals = fn, Signals()

    def run(self):
        try:
            self.signals.done.emit(self.fn())
        except Exception as exc:
            self.signals.failed.emit(str(exc) if isinstance(exc, RuntimeError) else '操作暂未完成，请稍后重试')


def blend_color(start, end, progress):
    return QColor.fromRgbF(
        start.redF() + (end.redF() - start.redF()) * progress,
        start.greenF() + (end.greenF() - start.greenF()) * progress,
        start.blueF() + (end.blueF() - start.blueF()) * progress,
        start.alphaF() + (end.alphaF() - start.alphaF()) * progress)


class GlassButton(QPushButton):
    def __init__(self, title, primary=False):
        super().__init__(title)
        self.primary = primary
        self.hover_progress = 0.0
        self.keyboard_focus = False
        self.hover_animation = QVariantAnimation(self)
        self.hover_animation.setDuration(200)
        self.hover_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.hover_animation.valueChanged.connect(self.set_hover_progress)

    def set_hover_progress(self, value):
        self.hover_progress = float(value)
        self.update()

    def animate_hover(self, active):
        self.hover_animation.stop()
        self.hover_animation.setStartValue(self.hover_progress)
        self.hover_animation.setEndValue(1.0 if active else 0.0)
        self.hover_animation.start()

    def enterEvent(self, event):
        self.animate_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.animate_hover(self.keyboard_focus and self.hasFocus())
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.keyboard_focus = event.reason() in (
            Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
            Qt.FocusReason.ShortcutFocusReason)
        if self.keyboard_focus:
            self.animate_hover(True)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.keyboard_focus = False
        self.animate_hover(self.underMouse())
        super().focusOutEvent(event)

    def paintEvent(self, event):
        colors = getattr(QApplication.instance(), 'button_colors', None)
        if colors is None:
            super().paintEvent(event)
            return
        top, bottom, hover, pressed = colors['primary' if self.primary else 'glass']
        progress = self.hover_progress if self.isEnabled() else 0.0
        if not self.isEnabled():
            top, bottom = colors['glass'][:2]
        top = blend_color(top, hover, progress)
        bottom = blend_color(bottom, hover, progress)
        if self.isDown() and self.isEnabled():
            top = bottom = pressed
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, top)
        gradient.setColorAt(1, bottom)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(self.rect(), 10, 10)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        self.style().drawControl(QStyle.ControlElement.CE_PushButtonLabel, option, painter, self)
        painter.end()


def button(title, callback, primary=False):
    value = GlassButton(title, primary)
    value.setCursor(Qt.CursorShape.PointingHandCursor)
    value.setMinimumHeight(42)
    if primary:
        value.setObjectName('primary')
    value.clicked.connect(callback)
    return value


class StatusLabel(QLabel):
    """Reserve the actual font's line height, including Windows fallback glyphs."""
    def __init__(self, text):
        super().__init__(text)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setContentsMargins(0, 4, 0, 4)

    def sync_height(self):
        self.ensurePolished()
        # The original layout could compress this row below one font line.
        self.setFixedHeight(max(38, self.fontMetrics().lineSpacing() + 12))
        self.updateGeometry()


def status_presentation(message, online):
    """Keep connection state stable while explaining progress and failures below."""
    heading = '已连接' if online else '未连接'
    default = '网络连接正常' if online else '连接 zut-stu 后，点击连接或等待自动认证'
    routine = ('未连接校园网', '已连接校园网', '连接成功', '已联网', '未联网', '已连接', '未连接')
    return heading, default if not message or message in routine else message


def scroll_content(parent):
    """Let small screens scroll instead of squeezing labels or hiding controls."""
    outer = QVBoxLayout(parent)
    outer.setContentsMargins(0, 0, 0, 0)
    scroll = QScrollArea()
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    content = QWidget()
    content.setObjectName('pageContent')
    layout = QVBoxLayout(content)
    layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
    scroll.setWidget(content)
    outer.addWidget(scroll)
    return layout, scroll


class NoticeDialog(GlassDialog):
    def __init__(self, parent=None, require=False):
        super().__init__(parent)
        self.setWindowTitle('使用须知与免责声明')
        self.resize(650, 560)
        layout = QVBoxLayout(self)
        heading = QLabel('使用该软件即同意《使用须知与免责声明》' if require else '使用须知与免责声明')
        heading.setWordWrap(True)
        heading.setObjectName('dialogHeading')
        layout.addWidget(heading)
        text, version, digest = consent.notice()
        details = QPlainTextEdit(text)
        details.setReadOnly(True)
        details.setObjectName('noticeText')
        layout.addWidget(details)
        metadata = '声明版本：' + version + '\n声明 SHA-256：' + digest
        self.receipt_hash = ''
        if consent.current():
            try:
                receipt = json.loads((ROOT / 'consent.json').read_text(encoding='utf-8'))
                self.receipt_hash = receipt['receiptSHA256']
                metadata += '\n同意记录 SHA-256：' + self.receipt_hash
            except (OSError, ValueError, KeyError):
                pass
        hashes = QLabel(metadata)
        hashes.setWordWrap(True)
        hashes.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        hashes.setObjectName('muted')
        layout.addWidget(hashes)
        row = QHBoxLayout()
        copy = button('复制同意哈希', lambda: QApplication.clipboard().setText(self.receipt_hash))
        copy.setEnabled(bool(self.receipt_hash))
        row.addWidget(copy)
        row.addStretch()
        row.addWidget(button('退出' if require else '关闭', self.reject))
        if require:
            agree = button('同意并继续', self.agree, True)
            agree.setAutoDefault(False)
            agree.setDefault(False)
            row.addWidget(agree)
        layout.addLayout(row)

    def agree(self):
        try:
            consent.accept()
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, '无法保存同意记录', str(exc) if isinstance(exc, RuntimeError) else '请检查用户目录的写入权限')
            return
        self.accept()


class ProfileDialog(GlassDialog):
    def __init__(self, window, index):
        super().__init__(window)
        self.owner, self.index = window, index
        self.setWindowTitle('修改配置%d' % index)
        self.resize(390, 290)
        form = QFormLayout(self)
        form.setSpacing(14)
        old = keychain(index) or {}
        self.account = QLineEdit(old.get('account', ''))
        self.account.setPlaceholderText('学号，不加运营商后缀')
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText('留空保留原密码' if old else '校园网密码')
        self.carrier = QComboBox()
        self.carrier.addItems(['中国移动', '中国电信', '中国联通'])
        self.carrier.setCurrentIndex(campus.SUFFIXES.index(old.get('suffix', '@cmcc')))
        form.addRow('账号', self.account)
        form.addRow('密码', self.password)
        form.addRow('运营商', self.carrier)
        hint = QLabel('账号密码仅保存在本机 Windows 凭据管理器。')
        hint.setWordWrap(True)
        hint.setObjectName('muted')
        form.addRow(hint)
        form.addRow(button('保存配置', self.save, True))

    def save(self):
        try:
            campus.save_profile(self.index, self.account.text(), self.password.text(), campus.SUFFIXES[self.carrier.currentIndex()])
        except RuntimeError as exc:
            QMessageBox.warning(self, '配置未保存', str(exc))
            return
        self.password.clear()
        self.owner.render()
        self.accept()


class SettingsDialog(GlassDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle('设置')
        self.setMinimumWidth(370)
        self.setMinimumHeight(360)
        layout, self.scroll = scroll_content(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(390, min(650, screen.height() - 64))
        title = QLabel('设置')
        title.setObjectName('dialogHeading')
        layout.addWidget(title)
        for index in (1, 2):
            layout.addWidget(button('修改配置%d' % index, lambda checked=False, i=index: owner.edit_profile(i)))
        self.auto = QCheckBox('自动连接校园网')
        self.auto.setChecked(campus.snapshot()['auto'])
        self.auto.toggled.connect(lambda _: owner.action('toggle'))
        layout.addWidget(self.auto)
        self.login_start = QCheckBox('登录 Windows 后启动')
        self.login_start.setEnabled(not owner.preview)
        if not owner.preview:
            self.login_start.setChecked(startup())
            self.login_start.toggled.connect(self.set_startup)
        layout.addWidget(self.login_start)
        self.pointer_glow = QCheckBox('光晕跟随鼠标')
        self.pointer_glow.setChecked(owner.follow_mouse)
        self.pointer_glow.toggled.connect(owner.set_follow_mouse)
        layout.addWidget(self.pointer_glow)
        layout.addWidget(button('主题色', owner.pick_color))
        layout.addWidget(button('查看日志', owner.show_logs))
        layout.addWidget(button('使用须知与免责声明', lambda: NoticeDialog(self).exec()))
        layout.addWidget(button('给作者一颗 ⭐️', lambda: QDesktopServices.openUrl(QUrl(REPOSITORY))))
        layout.addWidget(button('加入改进', lambda: QDesktopServices.openUrl(QUrl(REPOSITORY + '/issues'))))
        info = QLabel('ZUT Campus Windows ' + VERSION + ' · MIT 开源')
        info.setObjectName('muted')
        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(info)
        layout.addWidget(button('完成', self.accept))

    def set_startup(self, enabled):
        try:
            startup(enabled)
        except (OSError, RuntimeError):
            self.login_start.blockSignals(True)
            self.login_start.setChecked(not enabled)
            self.login_start.blockSignals(False)
            QMessageBox.warning(self, '登录启动未修改', '请使用安装版，并确认当前用户有权限修改登录启动项。')


class Window(GlassSurface, QWidget):
    def __init__(self, preview=False):
        super().__init__()
        self.prepare_glass()
        self.preview, self.busy, self.quitting = preview, False, False
        self.scheduler = Scheduler()
        self.job = None
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.setWindowTitle('ZUT Campus' + (' · 界面预览' if preview else ''))
        self.setWindowIcon(network_icon())
        self.setMinimumSize(380, 380)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(400, min(530, screen.height() - 64))
        self.accent = '#3182F6'
        self.follow_mouse = True
        try:
            appearance = json.loads((ROOT / 'appearance.json').read_text(encoding='utf-8'))
            if isinstance(appearance, dict):
                value = appearance.get('accent', '')
                if isinstance(value, str) and QColor(value).isValid():
                    self.accent = value
                self.follow_mouse = appearance.get('follow_mouse', True) is not False
        except (OSError, ValueError):
            pass
        layout, self.scroll = scroll_content(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        heading = QHBoxLayout()
        title = QLabel('ZUT Campus')
        title.setObjectName('heading')
        heading.addWidget(title)
        heading.addStretch()
        self.refresh_button = button('↻', lambda: self.action('check'))
        self.refresh_button.setFixedWidth(42)
        self.refresh_button.setToolTip('检查网络并校正联网时长')
        heading.addWidget(self.refresh_button)
        layout.addLayout(heading)
        card = QFrame()
        self.status_card = card
        card.setObjectName('statusCard')
        card.setMinimumHeight(148)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        card_layout = QVBoxLayout(card)
        card_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        card_layout.setContentsMargins(20, 20, 20, 20)
        self.status = StatusLabel('未连接')
        self.status.setObjectName('status')
        self.status_light = QLabel()
        self.status_light.setFixedSize(12, 12)
        self.status_light.setObjectName('statusLight')
        status_row = QHBoxLayout()
        status_row.setSpacing(10)
        status_row.addWidget(self.status_light)
        status_row.addWidget(self.status, 1)
        self.detail = QLabel('连接 zut-stu 后，即可自动认证')
        self.detail.setWordWrap(True)
        self.detail.setObjectName('muted')
        self.detail.setMinimumHeight(36)
        self.detail.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.duration = QLabel('联网时长 —')
        self.duration.setObjectName('muted')
        card_layout.addLayout(status_row)
        card_layout.addWidget(self.detail)
        card_layout.addSpacing(8)
        card_layout.addWidget(self.duration)
        layout.addWidget(card)
        self.connect_button = button('连接', self.connect, True)
        self.connect_button.setMinimumHeight(48)
        layout.addWidget(self.connect_button)
        self.profiles = []
        for i in (1, 2):
            value = button('配置%d' % i, lambda checked=False, index=i: self.select(index))
            self.profiles.append(value)
            layout.addWidget(value)
        self.settings_button = button('设置', self.open_settings)
        layout.addWidget(self.settings_button)
        layout.addStretch()
        self.footer = QLabel('自动连接已开启')
        self.footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.footer.setObjectName('muted')
        layout.addWidget(self.footer)
        self.tray = QSystemTrayIcon(network_icon(self.accent), self)
        menu = QMenu()
        menu.addAction('显示主窗口', self.reveal)
        self.tray_connect = menu.addAction('连接', self.connect)
        for index in (1, 2):
            menu.addAction('配置%d' % index, lambda checked=False, i=index: self.select(i))
        menu.addSeparator()
        menu.addAction('设置', self.open_settings)
        menu.addAction('退出', self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.reveal() if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) else None)
        if not preview and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.apply_theme()
        QApplication.styleHints().colorSchemeChanged.connect(
            self.apply_theme, Qt.ConnectionType.QueuedConnection)
        self.theme_timer = QTimer(self)
        self.theme_timer.timeout.connect(self.check_system_theme)
        self.theme_timer.start(700)
        self.render()
        layout.activate()
        natural_height = self.scroll.widget().minimumSizeHint().height() + 2
        self.resize(400, min(max(530, natural_height), screen.height() - 64))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.scan_count = 0
        if preview:
            self.render(dict(profile=1, configured=[False, False], auto=True,
                             metrics={'connected': True}, message='连接成功'))
            self.duration.setText('联网时长 00:26:00')
        else:
            QTimer.singleShot(250, lambda: self.action('check'))

    def check_system_theme(self):
        dark = system_dark_mode()
        if dark is None:
            dark = QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        if dark != self.dark:
            self.apply_theme()

    def apply_theme(self):
        dark = system_dark_mode()
        if dark is None:
            dark = QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        self.dark = dark
        scheme = Qt.ColorScheme.Dark if dark else Qt.ColorScheme.Light
        if QApplication.styleHints().colorScheme() != scheme:
            QApplication.styleHints().setColorScheme(scheme)
        accent = QColor(self.accent)
        hue = max(0, accent.hsvHue())
        saturation = min(0.60, accent.hsvSaturationF())
        action = QColor.fromHsvF(hue / 360, accent.hsvSaturationF(), 0.54).name()
        self.status_accent = QColor.fromHsvF(hue / 360, saturation * (0.54 if dark else 1), 1 if dark else 0.41).name()
        colors = dict(
            INK='#F2F6FF' if dark else '#202F46',
            MUTED='#B8C8DE' if dark else '#485A73',
            SURFACE='rgba(38, 51, 75, 143)' if dark else 'rgba(255, 255, 255, 143)',
            GLASS='rgba(37, 52, 76, 146)' if dark else 'rgba(255, 255, 255, 130)',
            EDGE='rgba(206, 225, 255, 51)' if dark else 'rgba(54, 82, 129, 44)',
            POPUP='#24334A' if dark else '#F7FAFF',
            DISABLED='#92A2B9' if dark else '#586B85',
            SCROLL='#8296B2' if dark else '#879BB8',
            ACTION=action,
            STATUS=self.status_accent,
        )
        glass_hover = QColor.fromHsvF(hue / 360, saturation * 0.58, 0.64 if dark else 1.0)
        glass_hover.setAlpha(150 if dark else 215)
        glass_pressed = QColor.fromHsvF(hue / 360, saturation * 0.8, 0.54 if dark else 0.91)
        glass_pressed.setAlpha(180 if dark else 225)
        QApplication.instance().button_colors = {
            'glass': (QColor(218, 232, 255, 36) if dark else QColor(255, 255, 255, 188),
                      QColor(181, 205, 242, 21) if dark else QColor(228, 236, 248, 150),
                      glass_hover, glass_pressed),
            'primary': (QColor(action), QColor(action),
                        QColor(action).lighter(116), QColor(action).darker(110)),
        }
        stylesheet = '''
            QWidget { font-family: "Microsoft YaHei UI", "Segoe UI"; font-size: 13px; color: INK; }
            Window, QDialog { background: transparent; }
            QWidget#pageContent, QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }
            QLabel { background: transparent; }
            QLabel#heading { font-size: 25px; font-weight: 700; }
            QLabel#dialogHeading { font-size: 20px; font-weight: 600; }
            QLabel#status { font-size: 24px; font-weight: 700; color: STATUS; }
            QLabel#muted { color: MUTED; font-size: 12px; }
            QFrame#statusCard {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 SURFACE, stop:1 GLASS);
                border: 1px solid EDGE; border-radius: 18px;
            }
            QPushButton { background: transparent; border: none; border-radius: 10px; padding: 7px 14px; }
            QPushButton:disabled { color: DISABLED; }
            QPushButton#primary { color: #FFFFFF; font-weight: 600; }
            QPushButton#primary:disabled { color: DISABLED; }
            QLineEdit, QComboBox, QPlainTextEdit { background: SURFACE; border: 1px solid EDGE; border-radius: 8px; padding: 8px; }
            QComboBox QAbstractItemView { background: POPUP; selection-background-color: ACTION; selection-color: white; }
            QCheckBox { spacing: 10px; padding: 5px; }
            QMenu { background: POPUP; border: 1px solid EDGE; padding: 5px; }
            QMenu::item { padding: 8px 25px; }
            QMenu::item:selected { background: ACTION; color: white; }
            QScrollBar:vertical { background: transparent; width: 8px; margin: 4px 1px; }
            QScrollBar::handle:vertical { background: SCROLL; border-radius: 3px; min-height: 24px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
        '''
        for token, value in colors.items():
            stylesheet = stylesheet.replace(token, value)
        QApplication.instance().setStyleSheet(stylesheet)
        self.refresh_glass(dark)
        for dialog in self.findChildren(GlassDialog):
            dialog.refresh_glass(dark)
        self.apply_status_color()
        self.status.sync_height()

    def apply_status_color(self):
        self.status.setStyleSheet('color: %s;' % ('#F2F6FF' if self.dark else '#202F46'))
        connected = getattr(self, 'online', False)
        color = '#34C759' if connected else '#FF6058'
        self.status_light.setStyleSheet('background: %s; border: none; border-radius: 6px;' % color)
        self.status_light.setAccessibleName('已连接' if connected else '未连接')

    def render(self, value=None):
        snap = value if isinstance(value, dict) and 'profile' in value else campus.snapshot()
        self.selected = snap['profile']
        self.online = bool(snap.get('metrics', {}).get('connected'))
        self.connect_button.setText('断开' if self.online else '连接')
        self.tray_connect.setText('断开' if self.online else '连接')
        for i, control in enumerate(self.profiles, 1):
            control.setText(('●  ' if i == self.selected else '○  ') + '配置%d' % i + ('' if snap['configured'][i-1] else ' · 未设置'))
        self.footer.setText('自动连接已开启' if snap['auto'] else '自动连接已暂停')
        result = snap.get('result', {})
        message = snap.get('message') or result.get('message')
        self.apply_status_color()
        heading, description = status_presentation(message, self.online)
        self.status.setText(heading)
        self.status.setToolTip(message or heading)
        self.status.sync_height()
        self.detail.setText(description)
        self.tray.setToolTip('ZUT Campus · ' + self.status.text())
        self.tray.setIcon(network_icon('#16845B' if self.online else self.accent))

    def dispatch(self, fn, callback=None, automatic=False):
        if self.busy or self.quitting:
            return
        self.busy = True
        for control in [self.connect_button, self.refresh_button, self.settings_button] + self.profiles:
            control.setEnabled(False)
        self.tray_connect.setEnabled(False)
        self.detail.setText('正在自动连接…' if automatic else '正在处理…')
        job = Task(fn)
        self.job = job
        def finished(value=None, error=None):
            self.busy = False
            self.job = None
            for control in [self.connect_button, self.refresh_button, self.settings_button] + self.profiles:
                control.setEnabled(True)
            self.tray_connect.setEnabled(True)
            failed = error is not None or (isinstance(value, dict) and value.get('category') in ('warning', 'error'))
            self.scheduler.completed(time.monotonic(), failed)
            if error:
                campus.result_snapshot(error, 'warning')
                campus.log(error)
            self.render(value)
            if callback:
                callback(value)
        job.signals.done.connect(lambda value: finished(value=value), Qt.ConnectionType.QueuedConnection)
        job.signals.failed.connect(lambda error: finished(error=error), Qt.ConnectionType.QueuedConnection)
        self.pool.start(job)

    def action(self, action):
        if self.preview:
            return
        self.dispatch(lambda: campus.perform_action(action))

    def connect(self):
        if self.busy:
            return
        if not self.online and not campus.preferences()['configured'][self.selected-1]:
            self.edit_profile(self.selected)
            if not campus.preferences()['configured'][self.selected-1]:
                return
        self.action('logout' if self.online else 'connect%d' % self.selected)

    def select(self, index):
        if self.busy or index == self.selected:
            return
        if self.online and not campus.preferences()['configured'][index-1]:
            self.edit_profile(index)
            if not campus.preferences()['configured'][index-1]:
                return
        self.action('switch%d' % index)

    def edit_profile(self, index):
        if self.preview or self.busy:
            return
        try:
            ProfileDialog(self, index).exec()
        except RuntimeError as exc:
            QMessageBox.warning(self, '无法读取配置', str(exc))

    def open_settings(self):
        if self.busy:
            return
        SettingsDialog(self).exec()

    def pick_color(self):
        color = QColorDialog.getColor(QColor(self.accent), self, '选择主题色')
        if color.isValid():
            self.accent = color.name()
            self.apply_theme()
            self.save_appearance()

    def set_follow_mouse(self, enabled):
        self.follow_mouse = enabled
        self.save_appearance()

    def save_appearance(self):
        if self.preview:
            return
        try:
            ROOT.mkdir(parents=True, exist_ok=True)
            temp = ROOT / 'appearance.json.new'
            temp.write_text(json.dumps({'accent': self.accent, 'follow_mouse': self.follow_mouse}),
                            encoding='utf-8')
            os.replace(temp, ROOT / 'appearance.json')
        except OSError:
            QMessageBox.warning(self, '外观设置未保存', '请检查用户目录的写入权限。')

    def show_logs(self):
        dialog = GlassDialog(self)
        dialog.setWindowTitle('运行日志')
        dialog.resize(620, 390)
        layout = QVBoxLayout(dialog)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        try:
            with (ROOT / 'windows-v2.log').open('rb') as stream:
                stream.seek(max(0, (ROOT / 'windows-v2.log').stat().st_size - 65536))
                value = stream.read().decode('utf-8', 'replace').splitlines()[-200:]
                text.setPlainText('\n'.join(value))
        except OSError:
            text.setPlainText('暂无运行日志')
        layout.addWidget(text)
        layout.addWidget(button('关闭', dialog.accept))
        dialog.exec()

    def tick(self):
        if self.preview or self.quitting:
            return
        snap = campus.snapshot()
        usage = snap['metrics']
        seconds = usage.get('duration_seconds')
        if seconds is not None:
            seconds = int(seconds + (max(0, time.time() - usage.get('sampled_at', time.time())) if usage.get('connected') else 0))
            self.duration.setText('联网时长 %02d:%02d:%02d' % (seconds // 3600, seconds // 60 % 60, seconds % 60))
        self.scan_count += 1
        if self.scan_count % 3 or self.busy:
            return
        try:
            ip = campus.wifi_ip()
        except RuntimeError:
            return
        if not ip:
            if self.online:
                campus.observe_usage(False, '')
                campus.result_snapshot('未连接校园网', 'info')
                self.render()
        if self.scheduler.due(time.monotonic(), ip, campus.preferences(), self.busy):
            index = campus.preferences()['profile']
            def automatic_login():
                message = campus.login(index, automatic=True)
                campus.result_snapshot(message, campus.message_category(message))
                return campus.snapshot()
            self.dispatch(automatic_login, automatic=True)

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.quitting or self.preview or not self.tray.isVisible():
            self.quit()
            event.accept()
        else:
            self.hide()
            event.ignore()

    def quit(self):
        self.quitting = True
        self.timer.stop()
        self.tray.hide()
        QApplication.instance().quit()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('ZUT Campus')
    app.setApplicationVersion(VERSION)
    app.setQuitOnLastWindowClosed(False)
    preview = '--preview' in sys.argv
    ROOT.mkdir(parents=True, exist_ok=True)
    name = 'ZUTCampus-' + hashlib.sha256(str(ROOT.resolve()).encode()).hexdigest()[:20]
    socket = QLocalSocket()
    if not preview:
        socket.connectToServer(name)
        if socket.waitForConnected(500):
            socket.write(b'show')
            socket.waitForBytesWritten(500)
            return 0
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not preview and not server.listen(name):
        QMessageBox.warning(None, '无法启动', '已有实例正在启动，请稍候后重试。')
        return 1
    if not preview and not consent.current():
        if NoticeDialog(require=True).exec() != QDialog.DialogCode.Accepted:
            return 0
    window = Window(preview)
    def show_existing():
        while server.hasPendingConnections():
            client = server.nextPendingConnection()
            client.disconnectFromServer()
            client.deleteLater()
        window.reveal()
    server.newConnection.connect(show_existing)
    if '--tray' not in sys.argv or preview or not window.tray.isVisible():
        window.show()
    if '--smoke-test' in sys.argv:
        # CI uses an isolated data directory and never contacts the portal.
        if not preview:
            raise RuntimeError('界面检查必须使用 --preview')
        settings = SettingsDialog(window)
        settings.show()
        def verify():
            try:
                titles = [b.text() for b in settings.findChildren(QPushButton)]
                assert '给作者一颗 ⭐️' in titles and '加入改进' in titles
                assert any('MIT 开源' in label.text() for label in settings.findChildren(QLabel))
                assert not window.busy
                destination = os.environ.get('ZUT_SMOKE_OUTPUT')
                if destination:
                    settings.grab().save(destination)
                report = os.environ.get('ZUT_SMOKE_REPORT')
                if report:
                    Path(report).write_text(json.dumps({'passed': True, 'version': VERSION, 'buttons': titles}, ensure_ascii=False), encoding='utf-8')
                window.quit()
            except Exception:
                app.exit(2)
        QTimer.singleShot(300, verify)
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())

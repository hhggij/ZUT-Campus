"""ZUT Campus for Windows. UI-thread-only widgets; serial background networking."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from PySide6.QtCore import Qt, QObject, Signal, QRunnable, QThreadPool, QTimer, QUrl
from PySide6.QtGui import QIcon, QColor, QPainter, QPen, QPixmap, QDesktopServices, QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QDialog, QFormLayout, QLineEdit, QComboBox, QCheckBox, QPlainTextEdit, QMessageBox,
    QColorDialog, QSystemTrayIcon, QMenu, QDialogButtonBox)

import campus
import consent
from scheduler import Scheduler
from win_platform import ROOT, ASSETS, VERSION, REPOSITORY, startup, keychain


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


def button(title, callback, primary=False):
    value = QPushButton(title)
    value.setCursor(Qt.CursorShape.PointingHandCursor)
    value.setMinimumHeight(42)
    if primary:
        value.setObjectName('primary')
    value.clicked.connect(callback)
    return value


class NoticeDialog(QDialog):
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


class ProfileDialog(QDialog):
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


class SettingsDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle('设置')
        self.setMinimumWidth(370)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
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
        self.login_start.setChecked(startup())
        self.login_start.toggled.connect(self.set_startup)
        layout.addWidget(self.login_start)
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


class Window(QWidget):
    def __init__(self, preview=False):
        super().__init__()
        self.preview, self.busy, self.quitting = preview, False, False
        self.scheduler = Scheduler()
        self.job = None
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.setWindowTitle('ZUT Campus' + (' · 界面预览' if preview else ''))
        self.setWindowIcon(network_icon())
        self.setMinimumSize(380, 440)
        self.resize(400, 470)
        self.accent = '#3182F6'
        try:
            value = json.loads((ROOT / 'appearance.json').read_text(encoding='utf-8')).get('accent', '')
            if QColor(value).isValid():
                self.accent = value
        except (OSError, ValueError):
            pass
        layout = QVBoxLayout(self)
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
        subtitle = QLabel('校园网连接助手')
        subtitle.setObjectName('muted')
        layout.addWidget(subtitle)
        card = QFrame()
        card.setObjectName('statusCard')
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 20, 20, 20)
        self.status = QLabel('就绪')
        self.status.setWordWrap(True)
        self.status.setObjectName('status')
        self.detail = QLabel('连接 zut-stu 后，即可自动认证')
        self.detail.setWordWrap(True)
        self.detail.setObjectName('muted')
        self.duration = QLabel('联网时长 —')
        self.duration.setObjectName('muted')
        card_layout.addWidget(self.status)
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
        self.render()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.scan_count = 0
        if preview:
            self.status.setText('已联网')
            self.detail.setText('校园网络连接正常')
            self.duration.setText('联网时长 00:26:00')
        else:
            QTimer.singleShot(250, lambda: self.action('check'))

    def apply_theme(self):
        hover = QColor(self.accent).darker(110).name()
        QApplication.instance().setStyleSheet('''
            QWidget { font-family: "Microsoft YaHei UI", "Segoe UI"; font-size: 13px; color: #22324B; }
            Window, QDialog { background: #F4F7FC; }
            QLabel { background: transparent; }
            QLabel#heading { font-size: 25px; font-weight: 700; }
            QLabel#dialogHeading { font-size: 20px; font-weight: 600; }
            QLabel#status { font-size: 26px; font-weight: 700; color: ACCENT; }
            QLabel#muted { color: #64748B; font-size: 12px; }
            QFrame#statusCard { background: #FFFFFF; border: 1px solid #E2E9F3; border-radius: 18px; }
            QPushButton { background: #FFFFFF; border: 1px solid #DAE3F0; border-radius: 10px; padding: 7px 14px; }
            QPushButton:hover { background: #EAF1FC; border-color: ACCENT; }
            QPushButton:pressed { background: #DBE8FB; }
            QPushButton:disabled { color: #94A3B8; background: #EEF2F7; }
            QPushButton#primary { background: ACCENT; color: #FFFFFF; border: none; font-weight: 600; }
            QPushButton#primary:hover { background: HOVER; }
            QPushButton#primary:disabled { background: #95B3DB; }
            QLineEdit, QComboBox { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 7px; padding: 8px; }
            QPlainTextEdit { background: white; border: 1px solid #DAE3F0; border-radius: 8px; padding: 8px; }
            QCheckBox { spacing: 10px; padding: 5px; }
            QMenu { background: #FFFFFF; border: 1px solid #DAE3F0; padding: 5px; }
            QMenu::item { padding: 8px 25px; }
            QMenu::item:selected { background: #EAF1FC; }
        '''.replace('ACCENT', self.accent).replace('HOVER', hover))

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
        if message:
            self.status.setText(message)
            self.status.setStyleSheet('font-size: 22px; color: %s' % ('#16845B' if self.online else self.accent))
        self.detail.setText('校园网络已连接' if self.online else '连接 zut-stu 后，点击连接或等待自动认证')
        self.tray.setToolTip('ZUT Campus · ' + self.status.text())
        self.tray.setIcon(network_icon('#16845B' if self.online else self.accent))

    def dispatch(self, fn, callback=None, automatic=False):
        if self.busy or self.quitting:
            return
        self.busy = True
        for control in [self.connect_button, self.refresh_button, self.settings_button] + self.profiles:
            control.setEnabled(False)
        self.tray_connect.setEnabled(False)
        self.status.setText('正在自动连接…' if automatic else '正在处理…')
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
            if not self.preview:
                temp = ROOT / 'appearance.json.new'
                temp.write_text(json.dumps({'accent': self.accent}), encoding='utf-8')
                os.replace(temp, ROOT / 'appearance.json')

    def show_logs(self):
        dialog = QDialog(self)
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

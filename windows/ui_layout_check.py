"""Offline appearance regression: real Windows font metrics and several sizes."""
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QPushButton, QLabel
from PySide6.QtTest import QTest
from app import Window, SettingsDialog


def main():
    app = QApplication(['ui-layout-check', '--preview'])
    app.setQuitOnLastWindowClosed(False)
    window = Window(preview=True)
    window.timer.stop()
    output = Path(os.environ['ZUT_UI_TEST_OUTPUT'])
    output.mkdir(parents=True, exist_ok=True)
    cases = []
    for width, height in [(380, 380), (400, 470), (400, 530), (560, 650)]:
        window.resize(width, height)
        window.show()
        for message, online in [('未连接校园网', False), ('连接成功', True),
                                ('认证已提交，联网检测暂不可用', False), ('密码错误，请修改配置1', False)]:
            window.render(dict(profile=1, configured=[False, False], auto=True,
                               metrics={'connected': online}, message=message))
            app.processEvents()
            QTest.qWait(70)
            label = window.status
            assert label.text() == ('已连接' if online else '未连接')
            assert window.status_light.accessibleName() == label.text()
            assert not window.status_light.geometry().intersects(label.geometry())
            required = label.fontMetrics().lineSpacing()
            available = label.contentsRect().height()
            assert available >= required + 2, (message, available, required)
            assert label.fontMetrics().horizontalAdvance(label.text()) <= label.contentsRect().width(), label.text()
            assert window.status_card.contentsRect().contains(label.geometry()), label.geometry()
            assert not label.geometry().intersects(window.detail.geometry())
            cases.append(dict(width=window.width(), height=window.height(), message=message,
                              font_line=required, status_height=available))
        if width == 400 and height == 530:
            window.render(dict(profile=1, configured=[False, False], auto=True,
                               metrics={'connected': False}, message='未连接校园网'))
            app.processEvents()
            window.grab().save(str(output/'Main-Offline.png'))
    settings = SettingsDialog(window)
    settings.resize(390, 420)
    settings.show()
    QTest.qWait(120)
    for control in settings.findChildren(QPushButton):
        assert control.height() >= control.fontMetrics().height() + 12, control.text()
    names = [b.text() for b in settings.findChildren(QPushButton)]
    assert '给作者一颗 ⭐️' in names and '加入改进' in names
    settings.scroll.verticalScrollBar().setValue(settings.scroll.verticalScrollBar().maximum())
    app.processEvents()
    settings.grab().save(str(output/'Settings-Small.png'))
    hints = app.styleHints()
    theme_samples = {}
    window.resize(400, 530)
    window.render(dict(profile=1, configured=[False, False], auto=True,
                       metrics={'connected': True}, message='连接成功'))
    settings.scroll.verticalScrollBar().setValue(0)
    for scheme in (Qt.ColorScheme.Light, Qt.ColorScheme.Dark):
        with patch('app.system_dark_mode', return_value=scheme == Qt.ColorScheme.Dark):
            window.check_system_theme()
            QTest.qWait(850)
        assert window.dark == (scheme == Qt.ColorScheme.Dark)
        assert hints.colorScheme() == scheme
        screenshot = window.grab()
        theme_samples[scheme.name] = screenshot.toImage().pixelColor(4, 4).lightness()
        primary = window.connect_button.grab().toImage()
        assert any(primary.pixelColor(x, y).lightness() > 220
                   for x in range(primary.width() // 3, primary.width() * 2 // 3)
                   for y in range(primary.height() // 3, primary.height() * 2 // 3)), scheme
        assert screenshot.save(str(output/f'Main-{scheme.name}.png'))
        assert settings.grab().save(str(output/f'Settings-{scheme.name}.png'))
    assert theme_samples['Light'] > theme_samples['Dark'] + 40, theme_samples
    settings.close()
    window.close()
    (output/'report.json').write_text(json.dumps(dict(passed=True, scale=os.environ.get('QT_SCALE_FACTOR','system'),
                                                     cases=cases, theme_samples=theme_samples),
                                                 ensure_ascii=False, indent=2), encoding='utf-8')
    print('PASS: 16 offline layout cases; settings controls; live light/dark switching')
    return 0


if __name__ == '__main__':
    sys.exit(main())

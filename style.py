"""TubeDrop desktop palette and scalable line artwork."""
from functools import lru_cache
from math import cos, pi, sin
from string import Template

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


def stylesheet(dark: bool) -> str:
    palette = dict(
        bg="#101522", card="#1A2132", ink="#F2F5FF", muted="#AAB7D0",
        line="#354159", subtle="#222D41", hover="#2C3C58", tint="#243E72",
        link="#A6C5FF", focus="#83ABFF", thumb="#536482", disabled="#8490AA",
    ) if dark else dict(
        bg="#F2F5FA", card="#FFFFFF", ink="#15213B", muted="#586883",
        line="#DBE2EF", subtle="#F6F8FC", hover="#E9EFFB", tint="#DFEBFF",
        link="#224FC2", focus="#365FE8", thumb="#BBC8DF", disabled="#808CA2",
    )
    return Template("""
    QWidget {
        color: $ink;
        font-family: "Malgun Gothic", "Microsoft YaHei UI", "Segoe UI";
        font-size: 15px;
        selection-background-color: #315DDA;
        selection-color: white;
    }
    QMainWindow, QWidget#central { background-color: $bg; }
    QDialog { background-color: $card; }
    QFrame#card, QFrame#header {
        background: $card; border: 1px solid $line; border-radius: 14px;
    }
    QFrame#header { border-radius: 0; border: none; border-bottom: 1px solid $line; }
    QLabel { background: transparent; border: none; }
    QLabel#brand { font-family: "Segoe UI"; font-size: 23px; font-weight: 700; }
    QLabel#title { font-size: 17px; font-weight: 700; }
    QLabel#muted { color: $muted; font-size: 13px; }
    QLabel#metric { color: $link; font-size: 13px; font-weight: 500; }
    QPushButton {
        border: 1px solid $line; border-radius: 8px; padding: 6px 12px;
        background: $card; min-height: 20px; font-size: 14px; font-weight: 500;
    }
    QPushButton#tools, QPushButton#quiet { background: transparent; border-color: transparent; padding: 6px 8px; }
    QPushButton#secondary { background: $subtle; padding: 6px 8px; }
    QPushButton#tools { padding-right: 24px; }
    QPushButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: center right; right: 6px; }
    QPushButton#secondary:hover, QPushButton:hover, QPushButton#tools:hover, QPushButton#quiet:hover { background: $hover; color: $link; }
    QPushButton#secondary:pressed, QPushButton:pressed, QPushButton#tools:pressed, QPushButton#quiet:pressed { background: $tint; }
    QPushButton#primary {
        font-weight: 600; background: #2C56DA; color: white; border-color: #2C56DA; padding: 8px 14px;
    }
    QPushButton#primary:hover { background: #234AC9; border-color: #234AC9; }
    QPushButton#primary:pressed { background: #193DAE; }
    QPushButton#danger { background: #BD2C40; color: white; border-color: #BD2C40; }
    QPushButton#danger:hover { background: #AA2235; border-color: #AA2235; }
    QPushButton#danger:pressed { background: #941D2E; }
    QPushButton#danger:focus { border-color: #FFB1BC; }
    QPushButton:focus, QPushButton#secondary:focus, QPushButton#tools:focus, QPushButton#quiet:focus { border-color: $focus; }
    QPushButton#primary:focus { border-color: #9CB8FF; }
    QPushButton#secondary:disabled, QPushButton#danger:disabled,
    QPushButton:disabled, QPushButton#tools:disabled, QPushButton#quiet:disabled, QPushButton#primary:disabled {
        color: $disabled; background: $subtle; border-color: $line;
    }
    QLineEdit, QPlainTextEdit, QComboBox {
        background: $subtle; border: 1px solid $line; border-radius: 8px; padding: 6px 8px;
        font-size: 14px;
    }
    QComboBox:hover, QLineEdit:hover, QPlainTextEdit:hover { border-color: $thumb; }
    QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QComboBox:on { background: $card; border-color: $focus; }
    QLineEdit:read-only { color: $muted; }
    QComboBox { padding-right: 20px; min-height: 20px; }
    QComboBox::drop-down { width: 0px; border: 0; }
    QComboBox QAbstractItemView, QMenu {
        font-size: 14px; border-radius: 10px; outline: none;
        background: $card; color: $ink; border: 1px solid $line;
        selection-background-color: $tint; selection-color: $ink; padding: 4px;
    }
    QComboBox QAbstractItemView::item {
        min-height: 24px; padding: 4px 8px; border-radius: 6px;
    }
    QMenu::item { padding: 8px 20px 8px 12px; border-radius: 6px; }
    QComboBox QAbstractItemView::item:hover { background: $hover; }
    QComboBox QAbstractItemView::item:selected, QMenu::item:selected {
        background: $tint; color: $link;
    }
    QMenu::item:disabled { color: $disabled; }
    QMenu::separator { height: 1px; background: $line; margin: 4px 8px; }
    QTableWidget {
        background: $card; alternate-background-color: $subtle; border: none;
        gridline-color: $line; selection-background-color: $tint;
        selection-color: $ink; font-size: 14px; outline: none;
    }
    QTableWidget::item { padding: 2px; border: none; border-bottom: 1px solid $line; }
    QTableWidget::item:hover { background: $hover; }
    QTableWidget::item:selected { color: $ink; background: $tint; }
    QHeaderView, QTableCornerButton::section { background: $subtle; border: none; }
    QHeaderView::section {
        background: $subtle; color: $muted; border: none; border-bottom: 1px solid $line;
        padding: 7px 2px; font-size: 13px; font-weight: 600;
    }
    QProgressBar {
        border: none; border-radius: 4px; background: $line;
        color: $ink; min-height: 8px; text-align: center;
    }
    QProgressBar::chunk { background: #416FF3; border-radius: 4px; }
    QScrollBar { background: transparent; border: none; }
    QScrollBar:vertical { width: 12px; }
    QScrollBar:horizontal { height: 10px; }
    QScrollBar::handle { background: $thumb; border-radius: 4px; }
    QScrollBar::handle:vertical { min-height: 32px; }
    QScrollBar::handle:horizontal { min-width: 26px; }
    QScrollBar::handle:hover { background: $muted; }
    QScrollBar::sub-line, QScrollBar::add-line { width: 0; height: 0; border: none; }
    QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
    QCheckBox { background: transparent; spacing: 7px; font-size: 14px; }
    QCheckBox::indicator, QTableWidget::indicator { width: 19px; height: 19px; }
    QToolTip { background: $card; color: $ink; border: 1px solid $line; padding: 6px; }
    """).substitute(palette)


@lru_cache(maxsize=80)
def icon(name, dark=False, white=False) -> QIcon:
    # Generate native raster variants for common Windows scale factors.
    image = QIcon()
    ink = QColor("#FFFFFF" if white else "#A6C5FF" if dark else "#305ACF")
    for size in (16, 18, 20, 22, 23, 24, 25, 27, 30, 32, 36, 40, 48, 60, 64, 80, 96, 128):
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(size / 24, size / 24)
        pen = QPen(ink, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)

        def points(*args):
            return QPolygonF([QPointF(x, y) for x, y in zip(args[::2], args[1::2])])

        def line(*args):
            p.drawPolyline(points(*args))

        try:
            if name == "logo":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#4355E2"))
                p.drawRoundedRect(QRectF(0, 0, 24, 24), 6, 6)
                p.setBrush(QColor("white"))
                p.drawPolygon(points(8.5, 4, 18, 10, 8.5, 16))
                pen.setColor(QColor("#79F8D9"))
                p.setPen(pen)
                line(6, 16, 6, 19, 18, 19, 18, 16)
            elif name == "plus":
                line(4, 12, 20, 12)
                line(12, 4, 12, 20)
            elif name == "paste":
                line(9, 5, 5, 5, 5, 21, 19, 21, 19, 5, 15, 5)
                p.drawRoundedRect(QRectF(9, 2, 6, 5), 1, 1)
                line(9, 12, 15, 12)
                line(9, 16, 13, 16)
            elif name == "moon":
                path = QPainterPath(QPointF(10, 3))
                path.cubicTo(-3, 7, 4, 26, 17, 20)
                path.quadTo(20, 18, 21, 15)
                path.cubicTo(13, 17, 7, 10, 10, 3)
                p.drawPath(path)
            elif name in ("sun", "settings"):
                p.drawEllipse(QRectF(8, 8, 8, 8))
                if name == "settings":
                    p.drawEllipse(QRectF(4, 4, 16, 16))
                for i in range(8):
                    x, y = cos(pi*i/4), sin(pi*i/4)
                    r = 8 if name == "settings" else 7
                    line(12+r*x, 12+r*y, 12+10*x, 12+10*y)
            elif name == "check":
                line(4, 12, 10, 18, 20, 6)
            elif name == "history":
                p.drawArc(QRectF(3, 3, 18, 18), 165*16, -310*16)
                line(3, 5, 3, 10, 8, 10)
                line(12, 7, 12, 12, 16, 14)
            elif name == "info":
                p.drawEllipse(QRectF(3, 3, 18, 18))
                line(12, 11, 12, 16)
                p.drawPoint(QPointF(12, 7.5))
            elif name == "update":
                p.drawArc(QRectF(3, 3, 18, 18), 25*16, 130*16)
                p.drawArc(QRectF(3, 3, 18, 18), 205*16, 130*16)
                line(15, 8, 20, 8, 20, 3)
                line(9, 16, 4, 16, 4, 21)
            elif name == "chevron":
                line(6, 9, 12, 15, 18, 9)
            elif name == "folder":
                line(2, 19, 2, 5, 9, 5, 12, 8, 22, 8, 22, 19, 2, 19)
            elif name == "download":
                line(12, 3, 12, 15)
                line(7, 10, 12, 15, 17, 10)
                line(3, 16, 3, 20, 21, 20, 21, 16)
            elif name == "retry":
                p.drawArc(QRectF(4, 4, 16, 16), -38*16, 300*16)
                line(13, 21, 10, 20, 12, 17)
            elif name == "stop":
                p.setBrush(ink)
                p.drawRoundedRect(QRectF(5, 5, 14, 14), 2, 2)
            elif name == "search":
                p.drawEllipse(QRectF(3, 3, 14, 14))
                line(15, 15, 21, 21)
            elif name == "trash":
                line(3, 6, 21, 6)
                line(9, 6, 9, 3, 15, 3, 15, 6)
                line(6, 6, 7, 21, 17, 21, 18, 6)
                for x in (10, 14):
                    line(x, 10, x, 17)
        finally:
            p.end()
        image.addPixmap(pix)
    return image

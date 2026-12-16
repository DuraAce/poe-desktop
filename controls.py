"""Accessible controls for the custom-painted Qt window."""

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QPainter, QRegularExpressionValidator
from PySide6.QtWidgets import QAbstractButton, QLineEdit

import theme as ui


class Action(QAbstractButton):
    """A keyboard- and pointer-activated region. Its parent paints the artwork."""

    def __init__(self, parent, rect, text, callback, *, hint="", style=None):
        super().__init__(parent)
        self.setText(text)
        self.setAccessibleName(text)
        self.setGeometry(*rect)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setToolTip(hint)
        self.clicked.connect(callback)
        self.paint_style = style

    @property
    def hot(self):
        return self.isEnabled() and (self.underMouse() or self.hasFocus())

    def enterEvent(self, event):
        self.parentWidget().update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.parentWidget().update()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.parentWidget().update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.parentWidget().update()

    def mouseDoubleClickEvent(self, event):
        # A double-click on the keystone should never immediately kill the boss.
        event.accept()

    def paintEvent(self, event):
        if not self.paint_style:
            return
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            if not self.isEnabled():
                p.setOpacity(0.45)
            if self.paint_style == "link":
                ui.label(
                    p,
                    (0, 0, self.width(), self.height()),
                    self.text(),
                    ui.font(14, True),
                    ui.IVORY if self.hot else ui.GOLD,
                )
            else:
                ui.button(
                    p,
                    (0.5, 0.5, self.width() - 1, self.height() - 1),
                    self.text(),
                    self.hot,
                    self.paint_style == "primary",
                )


class Field(QLineEdit):
    def __init__(self, parent, rect, name, numeric=None):
        super().__init__(parent)
        self.setAccessibleName(name)
        self.setGeometry(*rect)
        self.setFrame(False)
        self.setFont(ui.font(15))
        self.setStyleSheet("""
            QLineEdit {
                color: #f6e6c9; background: transparent; border: none;
                selection-background-color: #396764; selection-color: #fff;
            }
        """)
        if numeric:
            self.setMaxLength(19)
            self.setAlignment(Qt.AlignCenter)
            pattern = r"[0-9]*" if numeric == "whole" else r"[0-9]*\.?[0-9]*"
            self.setValidator(QRegularExpressionValidator(QRegularExpression(pattern), self))
            self.setPlaceholderText("0")
        else:
            self.setMaxLength(200)
            self.setPlaceholderText("What are you working on?")

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.parentWidget().update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.parentWidget().update()

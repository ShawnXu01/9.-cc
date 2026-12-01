"""Shared layout and positioning for lightweight popups attached to a calendar row."""
from __future__ import annotations

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget


class AnchoredCard(QWidget):
    def __init__(self, parent: QWidget, name: str, window_type: Qt.WindowType = Qt.WindowType.Popup):
        super().__init__(parent, window_type | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAccessibleName(name)
        self.setStyleSheet("""
            QFrame#anchoredCard { background: #23262c; border: 1px solid #454a54; border-radius: 14px; }
            QWidget#cardContent, QScrollArea { background: transparent; border: none; }
            QLabel { background: transparent; border: none; color: #eef0f4; font-size: 13px; }
            QLabel#cardTitle { font-size: 20px; font-weight: 700; }
            QLabel#cardCaption { color: #afb7c5; font-size: 12px; }
            QFrame#cardDivider { background: #414650; border: none; }
            QPushButton { background: #353b46; color: #eef0f4; border: 1px solid #4a5361;
                border-radius: 7px; padding: 6px 13px; }
            QPushButton:hover, QPushButton:focus { background: #434d5c; border-color: #76859a; }
            QPushButton#cardLink { text-align: left; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("anchoredCard")
        layout.addWidget(card)
        self._card_layout = QVBoxLayout(card)
        self._card_layout.setContentsMargins(16, 15, 16, 12)
        self._card_layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._content_widget = QWidget()
        self._content_widget.setObjectName("cardContent")
        self.content = QVBoxLayout(self._content_widget)
        self.content.setContentsMargins(0, 0, 0, 0)
        self.content.setSpacing(12)
        scroll.setWidget(self._content_widget)
        self._card_layout.addWidget(scroll, 1)

    @staticmethod
    def text_label(text: str, object_name: str = "") -> QLabel:
        label = QLabel(text)
        label.setObjectName(object_name)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        return label

    def add_footer(self) -> QHBoxLayout:
        divider = QFrame()
        divider.setObjectName("cardDivider")
        divider.setFixedHeight(1)
        self._card_layout.addWidget(divider)
        footer = QHBoxLayout()
        self._card_layout.addLayout(footer)
        return footer

    def show_at(self, anchor: QRect, *, beside: bool = False) -> None:
        screen = QGuiApplication.screenAt(anchor.center()) or self.screen()
        bounds = screen.availableGeometry().adjusted(8, 8, -8, -8)
        width = min(336, bounds.width())
        self.ensurePolished()
        self.layout().activate()
        chrome = self._card_layout.contentsMargins()
        content_width = max(1, width - chrome.left() - chrome.right())
        body_height = self.content.heightForWidth(content_width)
        if body_height < 0:
            body_height = self.content.sizeHint().height()
        desired_height = min(body_height + self.layout().minimumSize().height(), 460, bounds.height())
        space_right = bounds.right() - anchor.right()
        space_left = anchor.left() - bounds.left()
        if beside and max(space_right, space_left) >= width + 8:
            left = anchor.right() + 8 if space_right >= width + 8 else anchor.left() - width - 8
            top = min(max(anchor.top(), bounds.top()), bounds.bottom() - desired_height + 1)
            self.setGeometry(left, top, width, desired_height)
            self.show()
            return
        below = bounds.bottom() - anchor.bottom() - 4
        above = anchor.top() - bounds.top() - 4
        opens_below = below >= desired_height or below >= above
        height = min(desired_height, max(120, below if opens_below else above))
        left = min(max(anchor.left(), bounds.left()), bounds.right() - width + 1)
        top = anchor.bottom() + 5 if opens_below else anchor.top() - height - 4
        top = min(max(top, bounds.top()), bounds.bottom() - height + 1)
        self.setGeometry(left, top, width, height)
        self.show()

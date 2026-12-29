"""Reusable UI widgets: Apple-style cards, status panels, step page base."""
from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QLineEdit, QScrollArea, QLayout,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont

# ── Colour palette ──────────────────────────────────────────────
BG_LIGHT = "#f5f5f7"
CARD_BG = "#ffffff"
CARD_BORDER = "#d2d2d7"
ACCENT = "#007aff"
ACCENT_HOVER = "#0056b3"
TEXT_PRIMARY = "#1d1d1f"
TEXT_SECONDARY = "#6e6e73"
SUCCESS = "#157342"
WARNING = "#975000"
ERROR = "#c12b22"
DEMO_BANNER = "#fff3cd"


def _card_frame(border_color: str = CARD_BORDER, bg: str = CARD_BG) -> QFrame:
    f = QFrame()
    f.setObjectName("GuideCard")
    f.setStyleSheet(
        f"QFrame#GuideCard {{ background: {bg}; border: 1px solid {border_color};"
        f" border-radius: 10px; }}"
    )
    return f


def make_card(border_color: str = CARD_BORDER, bg: str = CARD_BG) -> QFrame:
    return _card_frame(border_color, bg)


def make_status_card() -> tuple:
    """Returns (card_frame, inner_layout) for a status/info card."""
    card = make_card("#b3d9f2", "#e8f4fd")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(14, 12, 14, 12)
    return card, lay


def make_error_card() -> tuple:
    card = make_card("#f5c6cb", "#fff5f5")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(14, 12, 14, 12)
    return card, lay


def make_label(text: str, bold: bool = False, color: str = TEXT_PRIMARY,
               size: int = 14, wrap: bool = True) -> QLabel:
    lbl = QLabel(text)
    lbl.setTextFormat(Qt.PlainText)
    lbl.setWordWrap(wrap)
    style = f"font-size: {size}px; color: {color};"
    if bold:
        style += " font-weight: bold;"
    lbl.setStyleSheet(style)
    return lbl


def make_primary_button(text: str) -> QPushButton:
    btn = QPushButton(text)
    btn.setStyleSheet(
        "QPushButton { padding: 10px 24px; background: #007aff; color: white;"
        " border-radius: 8px; font-weight: bold; font-size: 14px; }"
        "QPushButton:hover { background: #0056b3; }"
        "QPushButton:disabled { background: #c7c7cc; color: #8e8e93; }"
    )
    return btn


def make_secondary_button(text: str) -> QPushButton:
    btn = QPushButton(text)
    btn.setStyleSheet(
        "QPushButton { padding: 8px 18px; background: #e8e8ed; color: #1d1d1f;"
        " border-radius: 8px; font-size: 13px; }"
        "QPushButton:hover { background: #d2d2d7; }"
        "QPushButton:disabled { color: #8e8e93; }"
    )
    return btn


def make_danger_button(text: str) -> QPushButton:
    btn = QPushButton(text)
    btn.setStyleSheet(
        "QPushButton { padding: 8px 18px; background: #ff3b30; color: white;"
        " border-radius: 8px; font-size: 13px; }"
        "QPushButton:hover { background: #d32f2f; }"
    )
    return btn


def make_search_field(placeholder: str = "搜索…") -> QLineEdit:
    fld = QLineEdit()
    fld.setPlaceholderText(placeholder)
    fld.setStyleSheet(
        "QLineEdit { padding: 8px 12px; border: 1px solid #d2d2d7;"
        " border-radius: 8px; font-size: 14px; background: white; color:#1d1d1f; }"
        "QLineEdit:focus { border-color: #007aff; }"
    )
    return fld


# ── StepPage base ───────────────────────────────────────────────

class StepPage(QWidget):
    """Base class for a single step page. Provides title + scrollable content."""

    def __init__(self, step_id: int, title: str, parent=None):
        super().__init__(parent)
        self._step_id = step_id

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        content = QWidget()
        content.setStyleSheet("background: transparent;")
        self._content_layout = QVBoxLayout(content)
        self._content_layout.setSizeConstraint(QLayout.SetMinAndMaxSize)
        self._content_layout.setContentsMargins(28, 24, 28, 24)
        self._content_layout.setSpacing(14)

        # Title
        title_lbl = make_label(title, bold=True, size=20)
        self._content_layout.addWidget(title_lbl)

        # Subtitle / description
        self._desc_label: Optional[QLabel] = None

        scroll.setWidget(content)
        outer.addWidget(scroll)

    def set_description(self, text: str) -> None:
        if self._desc_label is None:
            self._desc_label = make_label(text, color=TEXT_SECONDARY, size=13)
            # Insert after title (index 1)
            self._content_layout.insertWidget(1, self._desc_label)
        else:
            self._desc_label.setText(text)

    def add_widget(self, w: QWidget) -> None:
        self._content_layout.addWidget(w)

    def add_layout(self, layout) -> None:
        self._content_layout.addLayout(layout)

    def add_stretch(self) -> None:
        if not getattr(self,'_has_trailing_spacer',False):
            self._content_layout.addStretch();self._has_trailing_spacer=True

    @property
    def step_id(self) -> int:
        return self._step_id

"""Alternate views within the same desktop widget."""

from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFontMetrics, QPainter
from PySide6.QtWidgets import QTextEdit, QWidget

import theme as ui
from controls import Action, Field
from ledger import Coins
from rates import Quote, Rates

WIDTH = ui.W - 12
COLS = (16, 184)


def amount(coins: Coins):
    return f"{coins.d:,} D  {coins.e:,} E"


def duration(seconds):
    minutes, seconds = divmod(max(0, seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"


def caption(p, x, y, text):
    ui.label(p, (x, y, WIDTH - x - 12, 21), text, ui.font(11, False, 1.35, True), ui.GOLD, ui.LEFT)


def note(p, y, text, color=ui.MUTED):
    ui.label(p, (13, y, WIDTH - 26, 42), text, ui.font(13), color, Qt.AlignCenter | Qt.TextWordWrap)


def amount_row(p, y, heading, value, color=ui.IVORY):
    ui.label(p, (16, y, 117, 30), heading, ui.font(14), ui.MUTED, ui.LEFT)
    ui.fitted(p, (119, y, 217, 30), value, ui.font(17, True), color, ui.RIGHT)


class Panel(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.home = window
        self.db = window.db
        self.setGeometry(6, 55, WIDTH, 354)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            ui.glow(p, WIDTH / 2, -70, 255, "#5e8378", 0.14)
            self.draw(p)


class Form(Panel):
    def __init__(self, window):
        super().__init__(window)
        self.fields = []
        self.error = ""

    def field(self, x, y, name, initial="", kind="whole"):
        edit = Field(self, (x + 4, y + 2, 144, 34), name, kind)
        edit.setText(initial)
        edit.textChanged.connect(self.refresh)
        self.fields.append(edit)
        return edit

    def refresh(self):
        self.error = ""
        self.update()

    def actions(self, text, callback):
        self.back = Action(self, (16, 298, 121, 40), "Cancel", self.home.show_map, style="button")
        self.submit = Action(self, (148, 298, 188, 40), text, callback, style="primary")

    def inputs(self, p):
        for edit in self.fields:
            x, y = edit.x() - 4, edit.y() - 2
            ui.bevel(
                p,
                (x + 0.5, y + 0.5, 151, 37),
                "#070a0b",
                ui.GOLD if edit.hasFocus() else ui.LINE,
                4,
            )

    def currency_labels(self, p, y):
        for x, name, title in zip(COLS, (ui.DIVINE, ui.EXALTED), ("Divine  (D)", "Exalted  (E)")):
            ui.sprite(p, name, x + 13, y + 13, 26)
            ui.label(p, (x + 32, y, 119, 26), title, ui.font(14), ui.IVORY, ui.LEFT)


class Settings(Form):
    title = "Settings"

    def __init__(self, window):
        super().__init__(window)
        r = self.db.rates
        self._quotes = [r.divine, r.exalted]
        self._switches = []
        for i, (x, inverse) in enumerate(zip(COLS, self.db.directions)):
            switch = Action(self, (x, 36, 152, 34), "", lambda checked=False, i=i: self._flip(i))
            switch.setCheckable(True)
            switch.setChecked(inverse)
            self._switches.append(switch)
            edit = self.field(x, 76, "", kind="decimal")
            edit.setMaxLength(40)  # Space for leading zeros in very small reciprocals.
            self._show_quote(i)
        self.divine_switch, self.exalted_switch = self._switches
        self.divine, self.exalted = self.fields
        self.minimum = self.field(16, 195, "Minimum RM", format(r.min_rm, "f"), "decimal")
        self.maximum = self.field(184, 195, "Maximum RM", format(r.max_rm, "f"), "decimal")
        self.actions("Save Settings", self.save)

    @staticmethod
    def _display(quote, inverse):
        if quote.inverse == inverse:
            return format(quote.value, "f")
        v = quote.reciprocal()
        return format(round(v, 9 - v.adjusted()).normalize(), "f")

    def _show_quote(self, i):
        switch, edit = self._switches[i], self.fields[i]
        unit = ("D", "E")[i]
        labels = (f"{unit} per RM", f"RM per {unit}")
        inverse = switch.isChecked()
        switch.setText(labels[inverse])
        switch.setAccessibleName(f"Switch to {labels[not inverse]}")
        switch.setToolTip(switch.accessibleName())
        edit.setAccessibleName(switch.text())
        if self._quotes[i] is not None:
            edit.setText(self._display(self._quotes[i], inverse))
        self.refresh()

    def _quote(self, i, inverse):
        # Only an edit should replace the exact quote with its rounded reciprocal.
        text = self.fields[i].text()
        source = self._quotes[i]
        if source is not None and text == self._display(source, inverse):
            return source
        return Quote(text, inverse)

    def _flip(self, i):
        try:
            self._quotes[i] = self._quote(i, not self._switches[i].isChecked())
        except ValueError:
            self._quotes[i] = None  # Leave an incomplete field editable in either direction.
        self._show_quote(i)

    def rates(self):
        return Rates(
            self._quote(0, self.divine_switch.isChecked()),
            self._quote(1, self.exalted_switch.isChecked()),
            self.minimum.text(),
            self.maximum.text(),
        )

    def draw(self, p):
        caption(p, 16, 10, "EXCHANGE RATES")
        for switch, name in zip(self._switches, (ui.DIVINE, ui.EXALTED)):
            x = switch.x()
            fill = "#393125" if switch.hot else "#23231e"
            edge = ui.GOLD if switch.hot else ui.LINE
            ui.bevel(p, (x + 0.5, 36.5, 151, 33), fill, edge, 4)
            ui.sprite(p, name, x + 18, 53, 25)
            ui.label(p, (x + 36, 36, 80, 34), switch.text(), ui.font(14), ui.IVORY, ui.LEFT)
            ui.line(p, x + 115, 44, x + 115, 62, edge)
            ui.label(p, (x + 116, 36, 35, 34), "↔", ui.font(19), ui.GOLD)
        ui.line(p, 16, 134, 336, 134, "#4c402d")
        caption(p, 16, 143, "BOSS DROP  ·  RM")
        for x, text in zip(COLS, ("Minimum", "Maximum")):
            ui.label(p, (x, 165, 151, 26), text, ui.font(14), ui.IVORY, ui.LEFT)
        self.inputs(p)
        try:
            rates = self.rates()
            carry = rates.e_per_d
            summary = f"1 D = {carry:,} E"
            if rates.raw_e_per_d != carry:
                raw = f"{rates.raw_e_per_d:,.4f}".rstrip("0").rstrip(".")
                summary = f"{raw} E per D   ·   Carry at {carry:,} E"
            ui.fitted(p, (16, 244, 320, 21), summary, ui.font(14), ui.TEAL)
            ui.label(
                p,
                (16, 265, 320, 21),
                "Coins carry over on pickup or withdrawal.",
                ui.font(13),
                ui.MUTED,
            )
        except ValueError as exc:
            note(p, 244, str(exc), "#ffaf8b")

    def save(self):
        try:
            directions = (self.divine_switch.isChecked(), self.exalted_switch.isChecked())
            self.db.configure(self.rates(), directions=directions)
        except ValueError:
            self.update()
            return
        self.home.show_map()


class Withdraw(Form):
    title = "Withdraw"

    def __init__(self, window):
        super().__init__(window)
        self.rates = self.db.rates
        self.available = self.db.balance
        self.divine = self.field(16, 135, "Divine orbs to withdraw")
        self.exalted = self.field(184, 135, "Exalted orbs to withdraw")
        self.exalted.editingFinished.connect(self.carry)
        self.actions("Withdraw Orbs", self.save)
        self.all = Action(self, (265, 12, 72, 30), "Use all", self.use_all, style="link")

    @property
    def value(self) -> Coins:
        d, e = int(self.divine.text() or "0"), int(self.exalted.text() or "0")
        if (d, e) == self.available:
            return self.available
        return Coins().adjusted(d, e, self.rates.e_per_d)

    @property
    def remaining(self) -> Coins:
        debit = self.value
        if debit == Coins():
            return self.available
        return self.available.adjusted(-debit.d, -debit.e, self.rates.e_per_d)

    def fill(self, coins):
        d, e = coins
        # Even an overdrawn amount should remain exact after carrying E.
        self.divine.setMaxLength(max(19, len(str(d))))
        self.divine.setText(str(d))
        self.exalted.setText(str(e))

    def use_all(self):
        self.fill(self.available)

    def carry(self):
        if int(self.exalted.text() or "0") >= self.rates.e_per_d:
            self.fill(self.value)

    def draw(self, p):
        caption(p, 16, 16, "AVAILABLE")
        ui.fitted(
            p,
            (16, 38, 320, 37),
            amount(self.available),
            ui.font(22, True),
            ui.IVORY,
            ui.LEFT,
        )
        ui.line(p, 16, 86, 336, 86, "#4c402d")
        self.currency_labels(p, 100)
        self.inputs(p)
        after = self.remaining
        amount_row(p, 190, "Withdrawal", amount(self.value))
        amount_row(p, 221, "Remaining", amount(after) if after.d >= 0 else "—", ui.TEAL)
        warning = self.error or ("That exceeds your available balance." if after.d < 0 else "")
        note(
            p, 248, warning or f"1 D = {self.rates.e_per_d:,} E", "#ffaf8b" if warning else ui.MUTED
        )

    def save(self):
        try:
            self.db.withdraw(*self.value)
        except ValueError as exc:
            self.error = str(exc)
            self.update()
            return
        self.home.show_map()


class CancelMap(Panel):
    title = "Leave Map"

    def __init__(self, window):
        super().__init__(window)
        self.keep = Action(
            self, (16, 262, 152, 40), "Keep Playing", window.show_map, style="primary"
        )
        self.cancel = Action(self, (184, 262, 152, 40), "Leave Map", self.leave, style="button")

    def draw(self, p):
        ui.sprite(p, "keystone", 176, 82, 76)
        ui.label(p, (10, 142, 332, 34), "Leave this map?", ui.font(21, True))
        note(
            p,
            183,
            "Your task will stay in the field. This run will end without a reward or history entry.",
        )

    def leave(self):
        self.db.cancel()
        self.home.show_map()


class Journal(Panel):
    title = "Journal"
    PAGE_SIZE = 3

    def __init__(self, window):
        super().__init__(window)
        self.midnight = QTimer(self)
        self.midnight.timeout.connect(self.refresh_stats)
        self.tabs = [
            Action(self, (x, 9, 160, 36), label, lambda checked=False, i=i: self.tab(i))
            for i, (x, label) in enumerate([(16, "Stats"), (176, "History")])
        ]
        self.newer = Action(
            self, (10, 309, 95, 34), "‹  Newer", lambda: self.page(-1), style="link"
        )
        self.older = Action(
            self, (247, 309, 95, 34), "Older  ›", lambda: self.page(1), style="link"
        )
        self.rows = [
            Action(
                self,
                (12, 57 + 82 * i, 328, 82),
                "View map",
                lambda checked=False, i=i: self.details(i),
            )
            for i in range(self.PAGE_SIZE)
        ]
        self.return_link = Action(
            self, (10, 306, 332, 38), "‹  Back to History", lambda: self.tab(1), style="link"
        )
        self.description = QTextEdit(self)
        self.description.setGeometry(16, 70, 320, 100)
        self.description.setReadOnly(True)
        self.description.setStyleSheet(
            "QTextEdit { background: transparent; color: #f6e6c9; border: none; }"
        )
        self.description.setFont(ui.font(16, True))
        self.offset = 0
        self.tab(0)

    def refresh_stats(self):
        self.stats = self.db.stats()
        now = datetime.now()
        tomorrow = now.date() + timedelta(days=1)
        midnight = datetime.combine(tomorrow, datetime.min.time())
        self.midnight.setSingleShot(True)
        self.midnight.setTimerType(Qt.PreciseTimer)
        self.midnight.start(max(1000, int((midnight.timestamp() - now.timestamp()) * 1000) + 100))
        self.update()

    def tab(self, index):
        if not index:
            self.refresh_stats()
        self.selected = index
        self.selected_entry = None
        self.return_link.hide()
        self.description.hide()
        self.entries = self.db.history(self.PAGE_SIZE + 1, self.offset) if index else []
        for i, row in enumerate(self.rows):
            row.setVisible(i < len(self.entries))
            if i < len(self.entries):
                row.setAccessibleName(self.entries[i].text or "Untitled map")
        self.newer.setVisible(index == 1 and self.offset > 0)
        self.older.setVisible(len(self.entries) > self.PAGE_SIZE)
        self.update()

    def page(self, step):
        self.offset += step * self.PAGE_SIZE
        self.tab(1)

    def details(self, i):
        self.selected_entry = self.entries[i]
        self.newer.hide()
        self.older.hide()
        for row in self.rows:
            row.hide()
        self.description.setPlainText(self.selected_entry.text or "Untitled map")
        self.description.show()
        self.return_link.show()
        self.update()

    def draw(self, p):
        ui.line(p, 16, 46, 336, 46, ui.LINE)
        for i, tab in enumerate(self.tabs):
            x = tab.x()
            active = i == self.selected
            if active:
                ui.line(p, x, 46, x + 160, 46, ui.GOLD, 2)
                ui.diamond(p, x + 80, 46, 3.5)
            ui.label(
                p,
                (x, 9, 160, 36),
                tab.text(),
                ui.font(16, True),
                ui.IVORY if active or tab.hot else ui.MUTED,
            )
        if not self.selected:
            self.draw_stats(p)
        elif self.selected_entry:
            self.draw_details(p)
        else:
            self.draw_history(p)

    def draw_stats(self, p):
        for i, (key, title) in enumerate(
            [("today", "Today"), ("week", "This Week"), ("lifetime", "Lifetime")]
        ):
            data = self.stats[key]
            y = 64 + 90 * i
            ui.label(p, (16, y, 150, 29), title, ui.font(18, True), ui.GOLD, ui.LEFT)
            count = f"{data.count:,} map" + ("" if data.count == 1 else "s")
            ui.label(p, (163, y, 173, 29), count, ui.font(14), ui.IVORY, ui.RIGHT)
            ui.icon(p, "time", 25, y + 47, ui.TEAL, 16)
            ui.label(
                p, (41, y + 34, 115, 26), duration(data.seconds), ui.font(14), ui.TEAL, ui.LEFT
            )
            ui.fitted(
                p,
                (154, y + 34, 182, 26),
                amount(data.earned),
                ui.font(16, True),
                ui.IVORY,
                ui.RIGHT,
            )
            if i < 2:
                ui.line(p, 16, y + 74, 336, y + 74, "#403727")
        ui.label(
            p,
            (10, 323, 332, 20),
            "Completed maps  ·  Time spent  ·  Orbs earned",
            ui.font(12),
            ui.MUTED,
        )

    def draw_history(self, p):
        if not self.entries:
            ui.icon(p, "journal", 176, 158, ui.GOLD, 39)
            note(p, 190, "Complete a map to see it here.")
            return
        face = ui.font(15, True)
        for i, ev in enumerate(self.entries[: self.PAGE_SIZE]):
            y = 57 + 82 * i
            if self.rows[i].hot:
                ui.bevel(p, (12, y, 328, 80), "#22231e", "#524630")
            task = QFontMetrics(face).elidedText(ev.text or "Untitled map", Qt.ElideRight, 292)
            ui.label(p, (20, y + 4, 294, 25), task, face, ui.IVORY, ui.LEFT)
            ui.label(p, (310, y + 3, 20, 26), "›", ui.font(20), ui.GOLD)
            start, end = (datetime.fromtimestamp(t) for t in (ev.started, ev.ended))
            stop_fmt = "%H:%M:%S" if start.date() == end.date() else "%b %d, %Y %H:%M:%S"
            times = start.strftime("%b %d, %Y  %H:%M:%S") + " – " + end.strftime(stop_fmt)
            ui.fitted(p, (20, y + 29, 314, 22), times, ui.font(13), ui.MUTED, ui.LEFT)
            ui.label(
                p,
                (20, y + 51, 106, 22),
                duration(ev.ended - ev.started),
                ui.font(13),
                ui.TEAL,
                ui.LEFT,
            )
            ui.fitted(
                p,
                (127, y + 50, 205, 24),
                amount(ev.reward),
                ui.font(15, True),
                ui.GOLD,
                ui.RIGHT,
            )
            ui.line(p, 16, y + 81, 336, y + 81, "#403727")
        ui.label(
            p,
            (122, 309, 108, 34),
            f"Page {self.offset // self.PAGE_SIZE + 1}",
            ui.font(13),
            ui.MUTED,
        )

    def draw_details(self, p):
        ev = self.selected_entry
        for i, (title, t) in enumerate([("Start", ev.started), ("End", ev.ended)]):
            stamp = datetime.fromtimestamp(t).strftime("%b %d, %Y   %H:%M:%S")
            amount_row(p, 175 + 31 * i, title, stamp)
        amount_row(p, 237, "Time spent", duration(ev.ended - ev.started), ui.TEAL)
        amount_row(p, 268, "Dropped", amount(ev.reward), ui.GOLD)

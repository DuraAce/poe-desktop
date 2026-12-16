"""Map Device — a small local task timer with a persistent orb wallet."""

import argparse
import sys
from contextlib import closing
from pathlib import Path
from time import time

if __name__ == "__main__" and sys.version_info < (3, 12):
    sys.exit("Map Device needs Python 3.12 or newer. Run .venv/bin/python app.py.")

from PySide6.QtCore import (
    QElapsedTimer,
    QEvent,
    QLockFile,
    QPoint,
    QSettings,
    Qt,
    QTimer,
)
from PySide6.QtGui import QFontMetrics, QIcon, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

import effects
import theme as ui
from controls import Action, Field
from ledger import Ledger
from panels import CancelMap, Journal, Settings, Withdraw, duration

APP_DIR = Path(__file__).resolve().parent

ACTIONS = {
    "idle": "Insert Keystone",
    "socketed": "Start Map",
    "running": "Defeat Boss",
    "kill": "Boss Slain",
    "drop": "Map Complete",
    "loot": "Collect Orbs",
    "reveal": "Map Rewards",
    "fly": "Into the Strongbox",
}
TRANSITIONS = {
    "kill": (effects.KILL_MS, "drop"),
    "drop": (effects.DROP_MS, "loot"),
    "reveal": (effects.REVEAL_MS, "fly"),
    "fly": (effects.FLY_MS, "idle"),
}


class MapWindow(QWidget):
    def __init__(self, db):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.db = db
        self.setWindowTitle("Map Device")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(ui.W, ui.H)
        self._drag = None
        self.panel = None
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.device = Action(self, (61, 56, 242, 267), "Insert Keystone", self.advance)
        self.task = Field(self, (58, 357, 277, 34), "Task")
        self.task.textEdited.connect(self.db.set_draft)
        self.task.returnPressed.connect(self.task.clearFocus)
        self.withdraw = Action(
            self, (250, 425, 96, 44), "Withdraw", lambda: self.open_panel(Withdraw)
        )
        self.journal = Action(
            self,
            (215, 10, 34, 36),
            "Stats and history",
            lambda: self.open_panel(Journal),
            hint="Stats and history",
        )
        self.settings = Action(
            self,
            (249, 10, 34, 36),
            "Settings",
            lambda: self.open_panel(Settings),
            hint="Reward settings",
        )
        self.minimize = Action(
            self, (288, 10, 31, 36), "Minimize", self.showMinimized, hint="Minimize"
        )
        self.close_button = Action(self, (319, 10, 31, 36), "Close", self.close, hint="Close")
        self.back = Action(
            self, (9, 8, 42, 40), "Return to map", self.show_map, hint="Return to map"
        )
        self.cancel = Action(self, (14, 62, 36, 36), "Leave map", self.cancel_map)
        self.show_map()

    def clear_panel(self):
        if self.panel is not None:
            self.panel.hide()
            self.panel.deleteLater()
            self.panel = None

    def open_panel(self, kind):
        if self.stage in TRANSITIONS:
            return
        if isinstance(self.panel, kind):
            self.show_map()
            return
        self.clear_panel()
        self.timer.stop()
        for control in (self.task, self.device, self.cancel):
            control.hide()
        self.back.show()
        self.panel = kind(self)
        self.panel.show()
        self.withdraw.setAccessibleName("Back" if kind is Withdraw else "Withdraw")
        self.update()

    def show_map(self):
        self.clear_panel()
        self.back.hide()
        self.withdraw.setAccessibleName("Withdraw")
        self.state = self.db.state
        self.totals = self.db.balance
        self.reward = self.state.reward
        if self.task.text() != self.state.draft:
            self.task.setText(self.state.draft)
        self.finished_seconds = 0
        # A history-only reset keeps unclaimed loot, even without its journal entry.
        if self.state.phase == "uncollected" and (latest := self.db.history(limit=1)):
            self.finished_seconds = latest[0].ended - latest[0].started
        self.set_stage("loot" if self.state.phase == "uncollected" else self.state.phase)

    def set_stage(self, stage):
        self.stage = stage
        self.clock.start()
        busy = stage in TRANSITIONS
        self.task.setVisible(stage in ("idle", "socketed", "running"))
        self.device.setVisible(not busy)
        self.device.setAccessibleName(ACTIONS[stage])
        self.cancel.setVisible(stage in ("socketed", "running"))
        hint = "Remove keystone" if stage == "socketed" else "Leave map without a reward"
        self.cancel.setToolTip(hint)
        self.cancel.setAccessibleName(hint)
        for control in (self.withdraw, self.journal, self.settings):
            control.setEnabled(not busy)
        self.schedule()
        self.update()

    def schedule(self):
        if self.panel or self.stage in ("idle", "socketed"):
            self.timer.stop()
        elif self.stage in TRANSITIONS:
            # An accepted pickup completes even if the widget is minimized.
            self.timer.start(80 if self.isMinimized() else 16)
        elif self.isMinimized():
            self.timer.stop()
        else:
            self.timer.start(66)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and hasattr(self, "stage"):
            self.schedule()

    def closeEvent(self, event):
        self.timer.stop()
        super().closeEvent(event)

    def advance(self):
        if self.panel is not None or self.stage in TRANSITIONS:
            return
        if self.stage == "loot":
            self.set_stage("reveal")
            return
        if self.stage == "idle":
            self.db.socket()
        elif self.stage == "socketed":
            self.db.start()
        elif self.stage == "running":
            try:
                self.db.defeat()
            except ValueError as exc:
                QMessageBox.warning(self, "Map Device", str(exc))
                self.show_map()
                return
            self.show_map()
            self.set_stage("kill")
            return
        self.show_map()

    def tick(self):
        if self.panel:
            return
        transition = TRANSITIONS.get(self.stage)
        if transition and self.clock.elapsed() >= transition[0]:
            if self.stage == "fly":
                try:
                    self.db.collect()
                except ValueError as exc:
                    self.timer.stop()
                    QMessageBox.warning(self, "Map Device", str(exc))
                self.show_map()
            else:
                self.set_stage(transition[1])
        elif self.isMinimized():
            return
        elif self.stage == "fly":
            self.update()
        else:
            self.update(5, 54, ui.W - 10, 300)

    def cancel_map(self):
        if self.stage == "socketed":
            self.db.cancel()
            self.show_map()
        elif self.stage == "running":
            self.open_panel(CancelMap)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.panel:
                if isinstance(self.panel, Journal) and self.panel.selected_entry:
                    self.panel.tab(1)
                else:
                    self.show_map()
            else:
                self.task.clearFocus()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if event.position().y() < 53:
                self._drag = event.globalPosition().toPoint() - self.pos()
            elif self.task.isVisible() and 354 <= event.position().y() <= 394:
                self.task.setFocus()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag = None
        super().mouseReleaseEvent(event)

    def draw_header(self, p):
        ui.background(p, self.panel.title if self.panel else None, self.back.hot)
        for name, action, x, selected in [
            ("journal", self.journal, 232, isinstance(self.panel, Journal)),
            ("settings", self.settings, 266, isinstance(self.panel, Settings)),
            ("minimize", self.minimize, 304, False),
            ("close", self.close_button, 334, False),
        ]:
            c = ui.GOLD if x < 300 else ui.MUTED
            if selected:
                c = ui.TEAL
            elif action.hot:
                c = "#ffbc9c" if name == "close" else ui.IVORY
            if not action.isEnabled():
                c = "#887d6c"
            ui.icon(p, name, x, 28, c, 20 if x < 300 else 16)

    def draw_map(self, p):
        ui.scene(p)
        hot = self.device.isVisible() and self.device.hot
        if self.stage == "idle":
            ui.empty_slot(p, hot)
        elif self.stage == "socketed":
            ui.glow(p, ui.CX, ui.CY, 56, "#13c1c1", 0.9 if hot else 0.68)
            ui.sprite(p, "keystone", ui.CX + 1, ui.CY + 2, 86)
        if self.stage in ("socketed", "running"):
            ui.icon(p, "cancel", 32, 80, ui.IVORY if self.cancel.hot else ui.GOLD, 19)
        ui.action_label(p, ACTIONS[self.stage], hot)
        elapsed = self.finished_seconds
        if self.stage == "running":
            elapsed = int(time()) - self.state.started
        ui.task_frame(p, duration(elapsed), self.stage == "running", self.task.hasFocus())
        if self.state.phase == "uncollected":
            face = ui.font(15)
            task = QFontMetrics(face).elidedText(
                self.state.draft or "Untitled map", Qt.ElideRight, 271
            )
            ui.label(p, (60, 354, 272, 40), task, face, ui.IVORY, ui.LEFT)
        effects.draw_encounter(p, self.stage, self.clock.elapsed(), *self.reward, hover=hot)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            w, h = ui.W, ui.H
            path = QPainterPath()
            path.addPolygon(
                ui.poly(
                    [
                        (10, 0),
                        (w - 10, 0),
                        (w, 10),
                        (w, h - 10),
                        (w - 10, h),
                        (10, h),
                        (0, h - 10),
                        (0, 10),
                    ]
                )
            )
            p.setClipPath(path)
            self.draw_header(p)
            ui.balance(p, *self.totals, self.withdraw.hot, isinstance(self.panel, Withdraw))
            if self.panel is None:
                self.draw_map(p)
            ui.frame(p)


def run_widget(db):
    app = QApplication([sys.argv[0]])
    app.setApplicationName("Map Device")
    app.setWindowIcon(QIcon(ui.art("MapBoss")))
    app.setStyleSheet(
        "QToolTip { color: #f6e6c9; background-color: #161a19; border: 1px solid #705537; padding: 4px; }"
    )
    window = MapWindow(db)
    prefs = QSettings(str(APP_DIR / "window.ini"), QSettings.IniFormat)
    pos = prefs.value("position")
    if isinstance(pos, QPoint) and any(
        s.availableGeometry().contains(pos + QPoint(80, 25)) for s in app.screens()
    ):
        window.move(pos)
    window.show()
    result = app.exec()
    prefs.setValue("position", window.pos())
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Map Device task timer", allow_abbrev=False)
    debug = parser.add_argument_group("debug commands").add_mutually_exclusive_group()
    debug.add_argument(
        "--reset-history",
        action="store_true",
        help="Clear map and withdrawal records and stats. Keep the wallet, task and settings.",
    )
    debug.add_argument(
        "--reset-test-data",
        action="store_true",
        help="Clear history, stats, wallet, task and pending loot. Keep reward settings.",
    )
    args = parser.parse_args(argv)
    lock = QLockFile(str(APP_DIR / "map-device.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if lock.error() == QLockFile.LockFailedError:
            print("Map Device is already open. Close the widget and try again.", file=sys.stderr)
        else:
            print(f"Could not lock the journal in {APP_DIR}.", file=sys.stderr)
        return 1
    try:
        with closing(Ledger(APP_DIR / "maps.sqlite3")) as db:
            if args.reset_history or args.reset_test_data:
                db.reset_history(clear_progress=args.reset_test_data)
                if args.reset_test_data:
                    print("Test data cleared. Reward settings kept.")
                else:
                    print("History and stats cleared. Wallet, task and settings kept.")
                return 0
            return run_widget(db)
    finally:
        lock.unlock()


if __name__ == "__main__":
    sys.exit(main())

"""Render the real widget with isolated sample data, without touching a user's journal."""

import os
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from app import TRANSITIONS, Journal, Ledger, MapWindow, Settings, Withdraw
from rates import Rates
from theme import H, W


def sheet(file, images):
    result = QPixmap(W * len(images) + 16 * (len(images) - 1), H)
    result.fill(QColor("#080a0a"))
    with QPainter(result) as p:
        for i, pic in enumerate(images):
            p.drawPixmap((W + 16) * i, 0, pic)
    result.save(str(ROOT / "docs" / file))


def preview():
    app = QApplication([])
    db = Ledger(":memory:")
    now = int(datetime(2026, 12, 15, 16, 30).timestamp())
    for i, (task, seconds, drop) in enumerate(
        [
            ("Practice scales", 850, 288),
            ("Organize receipts", 574, 192),
            ("Water the plants", 590, 130),
            ("Tidy the kitchen", 898, 191),
            ("Fold laundry", 1102, 185),
            ("Clear the inbox", 1049, 259),
        ]
    ):
        stop = now - (5 - i) * 2 * 3600 - 1800
        db.set_draft(task)
        db.socket()
        with patch("ledger.time", return_value=stop - seconds):
            db.start()
        with patch("ledger.time", return_value=stop), patch("ledger.randint", return_value=drop):
            db.defeat()
        db.collect()

    win = MapWindow(db)
    win.show()
    app.processEvents()
    frames, durations = [], []

    def capture(ms=0):
        win.timer.stop()
        win.clearFocus()
        with patch.object(win, "clock") as clock:
            clock.elapsed.return_value = ms
            return win.grab()

    def record(pixmap, delay_ms):
        image = pixmap.toImage().convertToFormat(QImage.Format_RGBA8888)
        frames.append(Image.frombytes("RGBA", (image.width(), image.height()), bytes(image.bits())))
        durations.append(delay_ms)

    with patch("ledger.time", return_value=now), patch("app.time", return_value=now):
        views = [capture()]
        db.set_draft("Footwork training for 20 min")
        win.advance()
        views.append(capture())
        with patch("ledger.time", return_value=now - 1105):
            win.advance()
        views.append(capture())
        sheet("design.png", views)
        record(views[0], 900)
        record(views[1], 950)
        for ms in range(0, 1400, 40):
            record(capture(ms), 40)
        with patch("ledger.randint", return_value=237):
            win.advance()
        views = []
        for stage, ms in [
            ("kill", 235),
            ("drop", 375),
            ("loot", 74),
            ("reveal", 560),
            ("fly", 555),
        ]:
            win.set_stage(stage)
            views.append(capture(ms))
        sheet("loot.png", views[2:])
        sheet("encounter.png", views[:3])
        for stage in ("kill", "drop", "loot", "reveal", "fly"):
            win.set_stage(stage)
            length = 1000 if stage == "loot" else TRANSITIONS[stage][0]
            for ms in range(0, length, 40):
                record(capture(ms), min(40, length - ms))
        db.collect()
        win.show_map()
        record(capture(), 1550)
        frames[0].save(
            ROOT / "docs" / "map-device.webp",
            save_all=True,
            append_images=frames[1:],
            duration=durations,
            loop=0,
            lossless=True,
            method=2,
        )
        win.open_panel(Settings)
        views = [capture()]
        win.open_panel(Withdraw)
        win.panel.fill((1, 50))
        views.append(capture())
        win.open_panel(Journal)
        views.append(capture())
        win.panel.tab(1)
        views.append(capture())
        sheet("panels.png", views)
        win.open_panel(Settings)
        win.panel.divine.setText("0.7")
        win.panel.exalted.setText("50.33")
        examples = [capture()]
        win.show_map()
        for totals in [(1_234_567, 891_234), (1_234_567_890, 987_654_321)]:
            win.totals = totals
            examples.append(capture())
        sheet("balances.png", examples)
        db.reset_history(clear_progress=True)
        db.configure(Rates(1, 100, "10.9", "10.9"))
        db.socket()
        db.start()
        db.defeat()
        db.collect()
        db.configure(Rates())
        win.show_map()
        win.open_panel(Settings)
        examples = [capture()]
        win.panel.divine_switch.click()
        win.panel.exalted_switch.click()
        win.panel.exalted.setText("0.1")
        win.panel.save()
        win.open_panel(Settings)
        examples.append(capture())
        win.open_panel(Withdraw)
        win.panel.fill((1, 0))
        examples.append(capture())
        sheet("exchange.png", examples)
    win.close()
    db.close()


if __name__ == "__main__":
    preview()

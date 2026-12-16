"""Drive actual Qt controls, using an in-memory journal and no desktop windows."""

import os
import unittest
from time import monotonic

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app import MapWindow
from ledger import Coins, Ledger, Rates
from panels import CancelMap, Journal, Settings, Withdraw
from rates import Quote
from theme import _balance_layout


class WidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.db = Ledger(":memory:")
        self.addCleanup(self.db.close)
        self.open_window()

    def open_window(self):
        self.win = MapWindow(self.db)
        self.win.show()
        self.addCleanup(self.win.close)
        self.app.processEvents()

    def click(self, widget):
        self.assertTrue(widget.isVisible())
        self.assertTrue(widget.isEnabled())
        QTest.mouseClick(widget, Qt.LeftButton)
        self.app.processEvents()

    def device(self):
        # Exercise hit testing at the center of the art, not just a programmatic click.
        self.assertIs(self.win.childAt(QPoint(182, 172)), self.win.device)
        self.click(self.win.device)

    def type_in(self, field, value):
        self.click(field)
        field.selectAll()
        QTest.keyClicks(field, value)
        self.app.processEvents()

    def wait_for(self, stage):
        deadline = monotonic() + 3.2
        while self.win.stage != stage and monotonic() < deadline:
            QTest.qWait(15)
        self.assertEqual(self.win.stage, stage)

    def test_real_clicks_defeat_reveal_and_flight(self):
        self.db.configure(Rates(1, 100, 2.37, 2.37))
        self.device()
        self.assertEqual(self.win.stage, "socketed")
        self.device()
        self.assertEqual(self.win.stage, "running")
        QTest.mouseDClick(self.win.device, Qt.LeftButton)
        self.assertEqual(self.win.stage, "running")
        self.type_in(self.win.task, "Footwork training for 20 min")
        self.device()
        self.assertEqual(self.win.stage, "kill")
        self.assertFalse(self.win.device.isVisible())
        self.assertEqual(self.db.history()[0].text, "Footwork training for 20 min")
        self.wait_for("drop")
        self.wait_for("loot")
        self.assertEqual(self.db.balance, Coins())
        self.device()
        self.assertEqual(self.win.stage, "reveal")
        self.assertEqual(self.win.reward, (2, 37))
        self.wait_for("fly")
        self.assertEqual(self.db.balance, Coins())
        self.wait_for("idle")
        self.assertEqual(self.win.totals, (2, 37))
        self.assertEqual(self.win.task.text(), "")
        self.assertEqual(len(self.db.history()), 1)

    def test_recovery_and_history(self):
        for i in range(4):
            self.db.set_draft("task " + str(i))
            self.db.socket()
            self.db.start()
            self.db.defeat()
            self.db.collect()
        self.win.show_map()
        self.device()
        self.device()
        self.device()
        self.win.close()
        self.assertFalse(self.win.timer.isActive())
        self.open_window()
        self.assertEqual(self.win.stage, "loot")
        self.device()
        self.win.close()
        self.open_window()
        self.assertEqual(self.win.stage, "loot")
        self.click(self.win.journal)
        j = self.win.panel
        self.assertIsInstance(j, Journal)
        self.assertEqual(j.stats["today"].count, 5)
        self.click(j.tabs[1])
        self.click(j.older)
        self.assertEqual(len(j.entries), 2)
        self.click(j.rows[1])
        self.assertEqual(j.description.toPlainText(), "task 0")
        QTest.keyClick(self.win, Qt.Key_Escape)
        self.click(j.newer)
        self.assertEqual(j.offset, 0)
        self.click(self.win.back)
        self.assertEqual(self.win.stage, "loot")

    def test_minimizing_during_pickup_finishes_the_transfer(self):
        self.db.socket()
        self.db.start()
        reward = self.db.defeat()
        self.win.show_map()
        self.device()
        self.click(self.win.minimize)
        self.assertTrue(self.win.isMinimized())
        self.wait_for("idle")
        self.assertEqual(self.db.balance, reward)
        self.assertFalse(self.win.timer.isActive())

    def test_carry_even_when_overdrawn(self):
        self.click(self.win.withdraw)
        form = self.win.panel
        self.type_in(form.divine, "1")
        self.type_in(form.exalted, "150")
        self.click(form.submit)
        self.assertEqual((form.divine.text(), form.exalted.text()), ("2", "50"))
        self.assertEqual(form.value, Coins(2, 50))
        self.assertEqual(self.db.balance, Coins())
        self.assertTrue(form.error)

    def test_decimal_rates_in_settings_and_withdrawal(self):
        self.click(self.win.settings)
        form = self.win.panel
        self.type_in(form.divine, "0.7")
        self.type_in(form.exalted, "50.33")
        self.click(form.submit)
        self.assertEqual(self.db.rates, Rates("0.7", "50.33"))
        self.click(self.win.settings)
        self.assertEqual(self.win.panel.exalted.text(), "50.33")
        self.click(self.win.withdraw)
        form = self.win.panel
        self.type_in(form.exalted, "72")
        self.click(form.divine)
        self.assertEqual((form.divine.text(), form.exalted.text()), ("1", "0"))

    def test_settings_switches_and_exact_reciprocals(self):
        self.click(self.win.settings)
        form = self.win.panel
        self.click(form.divine_switch)
        self.assertEqual(form.divine_switch.text(), "RM per D")
        self.type_in(form.divine, "3")
        self.click(form.exalted_switch)
        self.assertEqual(form.exalted.text(), "0.01")
        self.type_in(form.exalted, "0.03")
        self.assertEqual(form.rates().e_per_d, 100)
        for _ in range(3):
            self.click(form.divine_switch)
            self.click(form.divine_switch)
            self.assertEqual(form.divine.text(), "3")
        self.click(form.exalted_switch)
        self.click(form.submit)
        self.assertEqual(self.db.directions, (True, False))
        exact = Rates(Quote(3, True), Quote(".03", True))
        self.assertEqual(self.db.rates, exact)
        self.click(self.win.settings)
        form = self.win.panel
        self.assertEqual(form.divine.text(), "3")
        self.assertTrue(form.exalted.text().startswith("33.333"))
        self.click(form.submit)
        self.assertEqual(self.db.rates, exact)
        self.click(self.win.settings)
        form = self.win.panel
        self.click(form.exalted_switch)
        self.assertEqual(form.exalted.text(), "0.03")
        self.type_in(form.exalted, "0")
        self.click(form.submit)
        self.assertIs(self.win.panel, form)
        self.assertEqual(self.db.rates, exact)

    def test_wallet_and_withdrawal_previews_after_rate_change(self):
        self.db.configure(Rates(1, 100, 10.9, 10.9))
        self.db.socket()
        self.db.start()
        self.db.defeat()
        self.db.collect()
        self.win.show_map()
        self.assertEqual(self.win.totals, (10, 90))
        self.click(self.win.settings)
        self.type_in(self.win.panel.exalted, "10")
        self.click(self.win.panel.submit)
        self.assertEqual(self.win.totals, (10, 90))
        self.click(self.win.withdraw)
        form = self.win.panel
        self.assertEqual(form.available, (10, 90))
        self.assertEqual(form.remaining, (10, 90))
        self.click(form.all)
        self.assertEqual(form.value, (10, 90))
        self.assertEqual(form.remaining, (0, 0))
        self.click(form.back)
        self.assertEqual(self.win.totals, (10, 90))
        self.click(self.win.withdraw)
        form = self.win.panel
        self.type_in(form.exalted, "1")
        self.assertEqual(form.remaining, (18, 9))
        self.assertEqual(self.win.totals, (10, 90))
        self.click(form.submit)
        self.assertEqual(self.win.totals, (18, 9))

    def test_balances_fit_without_collisions(self):
        for d, e in ((1, 50), (12_345_678, 123_456_789), (2**63 - 1, 0), (0, 2**63 - 2)):
            texts = (f"{d:,} D", f"{e:,} E")
            face, size, offset, coords = _balance_layout(texts)
            metrics = QFontMetricsF(face)
            self.assertEqual(coords[0][1] == coords[1][1], d == 1)
            for i, (x, y) in enumerate(coords):
                right = coords[1][0] - size / 2 if i == 0 and y == coords[1][1] else 245
                self.assertLessEqual(x + offset + metrics.horizontalAdvance(texts[i]), right)
                self.assertLessEqual(metrics.height(), 26)

    def test_settings_wallet_and_cancel(self):
        self.click(self.win.settings)
        s = self.win.panel
        self.assertIsInstance(s, Settings)
        self.type_in(s.minimum, "4")
        self.click(s.submit)
        self.assertIs(s, self.win.panel)
        self.assertEqual(self.db.rates, Rates())
        self.type_in(s.minimum, "2.5")
        self.type_in(s.maximum, "2.5")
        self.click(s.submit)
        self.assertIsNone(self.win.panel)
        self.db.socket()
        self.db.start()
        self.db.defeat()
        self.db.collect()
        self.win.show_map()
        self.assertEqual(self.win.totals, (2, 50))
        self.click(self.win.withdraw)
        w = self.win.panel
        self.assertIsInstance(w, Withdraw)
        self.type_in(w.divine, "3")
        self.click(w.submit)
        self.assertTrue(w.error)
        self.assertEqual(self.db.balance, Coins(2, 50))
        self.type_in(w.divine, "0")
        self.type_in(w.exalted, "150")
        self.click(w.divine)
        self.assertEqual((w.divine.text(), w.exalted.text()), ("1", "50"))
        self.click(w.submit)
        self.assertEqual(self.win.totals, (1, 0))
        self.device()
        self.click(self.win.cancel)
        self.assertEqual(self.win.stage, "idle")
        self.device()
        self.device()
        self.click(self.win.cancel)
        self.assertIsInstance(self.win.panel, CancelMap)
        self.click(self.win.panel.cancel)
        self.assertEqual(self.win.stage, "idle")
        self.assertEqual(len(self.db.history()), 1)


if __name__ == "__main__":
    unittest.main()

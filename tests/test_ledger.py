import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from ledger import Coins, Ledger, MapEvent, Rates, State, Stats
from rates import Quote


class RateTests(unittest.TestCase):
    def test_decimal_exchange_and_half_up_carry(self):
        rates = Rates("0.7", "50.33")
        self.assertEqual(rates.raw_e_per_d, Decimal("71.9"))
        self.assertEqual(rates.e_per_d, 72)
        self.assertEqual(rates.split(71), (0, 71))
        self.assertEqual(rates.split(72), (1, 0))
        self.assertEqual(rates.split(150), (2, 6))
        self.assertEqual((rates.min_e, rates.max_e), (51, 150))
        self.assertEqual(Rates(1, "10.5").e_per_d, 11)
        self.assertEqual(Rates(1, "10.49").e_per_d, 10)
        self.assertEqual(Rates(3, 100).e_per_d, 33)
        self.assertEqual(Rates(5, 1).e_per_d, 1)

    def test_positive_fixed_drops_round_to_whole_orbs(self):
        for e, rm, expected in [("50.33", 1, 50), ("50.33", 2, 101), (5, ".5", 3), (1, ".1", 1)]:
            with self.subTest(e=e, rm=rm):
                rates = Rates(1, e, rm, rm)
                self.assertEqual((rates.min_e, rates.max_e), (expected, expected))

    def test_carry_and_exact_decimal_bounds(self):
        self.assertEqual(Rates().split(250), (2, 50))
        rates = Rates("0.25", "120", "0.45", "1.99")
        self.assertEqual(rates.e_per_d, 480)
        self.assertEqual((rates.min_e, rates.max_e), (54, 238))
        self.assertEqual(rates.split(960), (2, 0))
        self.assertEqual(Rates(2, 100, 0, 1).min_e, 1)
        self.assertEqual(Rates(2, 100, "0.071", "0.09").min_e, 8)
        self.assertEqual(Rates(2, 100, "0.29", "0.29").max_e, 29)

    def test_reject_invalid_settings_and_unpayable_ranges(self):
        for values in [
            (0, 100),
            (1, 0),
            (1, -5),
            ("", 100),
            (1, ""),
            ("NaN", 5),
            (1, "Infinity"),
            (1, 100, -1, 2),
            (1, 100, 3, 2),
            (1, 100, 0, 0),
            (1, 100, ".001", ".009"),
            (1, 100, 1, "1e30"),
        ]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                Rates(*values)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "saved" / "maps.sqlite3"
        self.db = self.open_ledger()

    def open_ledger(self):
        ledger = Ledger(self.path)
        self.addCleanup(ledger.close)
        return ledger

    def complete_map(self, text="", collect=True):
        self.db.socket()
        self.db.start()
        self.db.set_draft(text)
        self.db.defeat()
        if collect:
            self.db.collect()

    def test_integer_rate_migration_and_exact_decimal_storage(self):
        legacy = self.path.with_name("legacy.sqlite3")
        with closing(sqlite3.connect(legacy)) as conn:
            conn.executescript("""
                CREATE TABLE profile (
                    id INTEGER PRIMARY KEY, d_per_rm TEXT, e_per_rm INTEGER,
                    min_rm TEXT, max_rm TEXT, phase TEXT, draft TEXT,
                    started INTEGER, reward INTEGER, balance INTEGER
                );
                INSERT INTO profile VALUES (1, '2', 200, '1', '4', 'running', 'Task', 123, 0, 400);
            """)
        precise = "50.3300000000000001"
        with closing(Ledger(legacy)) as db:
            self.assertEqual(db.rates, Rates(2, 200, 1, 4))
            self.assertEqual(db.state, State("running", "Task", 123, Coins()))
            self.assertEqual(db.balance, Coins(4, 0))
            db.configure(Rates("0.7", precise))
        with closing(Ledger(legacy)) as db:
            self.assertEqual(db.rates.e_per_rm, Decimal(precise))
            self.assertEqual(db.balance, Coins(4, 0))

    def test_decimal_drop_collection_and_withdrawal(self):
        self.db.configure(Rates("0.7", "50.33", 3, 3))
        self.complete_map()
        self.assertEqual(self.db.history()[0].reward, Coins(2, 7))
        self.assertEqual(self.db.balance, (2, 7))
        self.assertEqual(self.db.withdraw(1, 0), Coins(1, 0))
        self.assertEqual(self.db.balance, (1, 7))

    def test_migrate_pending_map_and_old_records_once(self):
        path = self.path.with_name("old.sqlite3")
        with closing(sqlite3.connect(path)) as conn:
            conn.executescript("""
                CREATE TABLE profile (
                    id INTEGER PRIMARY KEY, d_per_rm TEXT, e_per_rm TEXT,
                    min_rm TEXT, max_rm TEXT, phase TEXT, draft TEXT,
                    started INTEGER, reward INTEGER, balance INTEGER
                );
                INSERT INTO profile VALUES
                    (1,'1','100','1','3','uncollected','Test',123,245,1090);
                CREATE TABLE maps(started INTEGER, ended INTEGER, description TEXT, reward INTEGER);
                INSERT INTO maps VALUES (123,125,'Test',245);
                CREATE TABLE withdrawals(created INTEGER, amount INTEGER);
                INSERT INTO withdrawals VALUES (120,155);
            """)
        with closing(Ledger(path)) as db:
            self.assertEqual(db.balance, Coins(10, 90))
            db.configure(Rates(1, 10))
        with closing(Ledger(path)) as db:
            self.assertEqual(db.state, State("uncollected", "Test", 123, Coins(2, 45)))
            self.assertEqual(db.history(), [MapEvent(123, 125, "Test", Coins(2, 45))])
            self.assertEqual(db.balance, Coins(10, 90))
            db.collect()
            self.assertEqual(db.balance, Coins(25, 5))
        with closing(sqlite3.connect(path)) as conn:
            self.assertEqual(
                conn.execute("SELECT amount_d,amount_e FROM withdrawals").fetchone(), (1, 55)
            )
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone(), ("ok",))

    def test_change_rate_carries_only_on_next_withdrawal(self):
        self.db.configure(Rates(1, 100, "10.9", "10.9"))
        self.complete_map()
        self.assertEqual(self.db.balance, Coins(10, 90))
        self.db.configure(Rates(1, 10))
        self.db.close()
        self.db = self.open_ledger()
        self.assertEqual(self.db.balance, Coins(10, 90))
        self.assertEqual(self.db.stats()["lifetime"].earned, Coins(10, 90))
        self.assertEqual(self.db.history()[0].reward, Coins(10, 90))
        with self.assertRaises(ValueError):
            self.db.withdraw(19, 1)
        self.assertEqual(self.db.balance, Coins(10, 90))
        self.db.withdraw(1, 0)
        self.assertEqual(self.db.balance, Coins(18, 0))
        self.db.configure(Rates(1, 200))
        self.assertEqual(self.db.balance, Coins(18, 0))
        self.db.withdraw(0, 1)
        self.assertEqual(self.db.balance, Coins(17, 199))

    def test_change_rate_then_collect_keeps_existing_divines(self):
        self.db.configure(Rates(1, 100, "10.9", "10.9"))
        self.complete_map()
        self.db.configure(Rates(Quote("1", True), Quote("0.1", True), "0.1", "0.1"))
        self.complete_map(collect=False)
        self.assertEqual(self.db.balance, Coins(10, 90))
        self.assertEqual(self.db.state.reward, Coins(0, 1))
        self.db.collect()
        self.assertEqual(self.db.balance, Coins(19, 1))
        self.db.configure(Rates(1, 1000))
        self.assertEqual(self.db.balance, Coins(19, 1))
        self.assertEqual(self.db.stats()["lifetime"].earned, Coins(19, 1))

    def test_exact_quote_and_display_direction_survive_restart(self):
        rates = Rates(Quote("3", True), Quote("0.03", True), ".03", ".06")
        self.db.configure(rates, directions=(False, True))
        self.db.close()
        self.db = self.open_ledger()
        self.assertEqual(self.db.directions, (False, True))
        self.assertEqual(self.db.rates, rates)
        self.assertEqual((self.db.rates.min_e, self.db.rates.max_e), (1, 2))

    def test_reset_preserves_progress_by_default(self):
        self.complete_map("Collected")
        self.complete_map("Pending", collect=False)
        before = self.db.balance, self.db.state, self.db.rates
        self.db.reset_history()
        self.assertEqual((self.db.balance, self.db.state, self.db.rates), before)
        self.assertEqual(self.db.history(), [])
        self.assertEqual(self.db.stats()["lifetime"], Stats())
        self.db.collect()
        self.assertEqual(self.db.balance, before[0].adjusted(*before[1].reward, before[2].e_per_d))

    def test_reset_clears_journal_wallet_and_map_only(self):
        rates = Rates("0.7", "50.33", 3, 3)
        self.db.configure(rates)
        self.complete_map("Collected")
        self.db.withdraw(1, 0)
        self.complete_map("Pending", collect=False)
        self.db.reset_history(clear_progress=True)
        self.db.close()
        self.db = self.open_ledger()
        self.assertEqual(self.db.state, State("idle", "", None, Coins()))
        self.assertEqual(self.db.balance, Coins())
        self.assertEqual(self.db.history(), [])
        self.assertEqual(self.db.stats()["lifetime"], Stats())
        self.assertEqual(self.db.rates, rates)
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(conn.execute("SELECT * FROM withdrawals").fetchall(), [])

    def test_reset_is_atomic(self):
        self.complete_map("Keep this map")
        self.db.withdraw(0, 1)
        self.db.socket()
        self.db.start()
        before = self.db.history(), self.db.balance, self.db.state
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("""
                CREATE TRIGGER reject_clear BEFORE DELETE ON withdrawals
                BEGIN SELECT RAISE(ABORT, 'simulated failure'); END
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.reset_history()
        self.assertEqual((self.db.history(), self.db.balance, self.db.state), before)

    def test_restart_at_each_stage_and_claim_only_once(self):
        note = "Footwork training for 20 min"
        self.assertEqual(self.db.rates, Rates())
        self.db.configure(Rates(1, 100, 1.25, 2.75))
        self.db.set_draft(note)
        self.db.socket()
        self.db.close()
        self.db = self.open_ledger()
        self.assertEqual(self.db.state, State("socketed", note, None, Coins()))
        with patch("ledger.time", return_value=1000):
            self.db.start()
        self.db.close()
        self.db = self.open_ledger()
        self.assertEqual(self.db.state, State("running", note, 1000, Coins()))
        with (
            patch("ledger.time", return_value=2200),
            patch("ledger.randint", return_value=250) as roll,
        ):
            self.assertEqual(self.db.defeat(), Coins(2, 50))
            roll.assert_called_once_with(125, 275)
        self.db.close()
        self.db = self.open_ledger()
        self.assertEqual(self.db.state, State("uncollected", note, 1000, Coins(2, 50)))
        self.assertEqual(self.db.history(), [MapEvent(1000, 2200, note, Coins(2, 50))])
        self.assertEqual(self.db.balance, Coins())
        self.assertEqual(self.db.stats()["lifetime"], Stats(1, 1200, Coins(2, 50)))
        with self.assertRaises(ValueError):
            self.db.withdraw(0, 1)
        other = self.open_ledger()
        self.assertEqual(other.collect(), Coins(2, 50))
        with self.assertRaises(ValueError):
            self.db.collect()
        self.assertEqual(self.db.state, State("idle", "", None, Coins()))
        self.assertEqual(self.db.balance, Coins(2, 50))
        self.assertEqual(len(self.db.history()), 1)

    def test_invalid_transitions_and_cancellation(self):
        for action in (self.db.start, self.db.defeat, self.db.collect, self.db.cancel):
            with self.assertRaises(ValueError):
                action()
        self.db.set_draft("Try again")
        self.db.socket()
        self.db.cancel()
        self.db.socket()
        self.db.start()
        self.db.cancel()
        self.assertEqual(self.db.state, State("idle", "Try again", None, Coins()))
        self.assertEqual(self.db.history(), [])
        self.complete_map(collect=False)
        for action in (self.db.socket, self.db.defeat, self.db.cancel):
            with self.assertRaises(ValueError):
                action()
        with self.assertRaises(ValueError):
            self.db.set_draft("Too late")
        self.assertEqual(len(self.db.history()), 1)

    def test_withdrawals_and_rate_changes_preserve_coins(self):
        self.db.configure(Rates(1, 100, 2.5, 2.5))
        self.complete_map()
        for d, e in [(0, 0), (-1, 1), (1, -1), (0, 251), (3, 0), (0, 0.5)]:
            with self.subTest(d=d, e=e), self.assertRaises(ValueError):
                self.db.withdraw(d, e)
        self.assertEqual(self.db.withdraw(0, 75), Coins(0, 75))
        self.assertEqual(self.db.balance, (1, 75))
        self.db.configure(Rates(2, 100))
        self.db.close()
        self.db = self.open_ledger()
        self.assertEqual(self.db.balance, (1, 75))
        self.assertEqual(self.db.history()[0].reward, Coins(2, 50))
        self.assertEqual(self.db.withdraw(1, 75), Coins(2, 25))
        self.assertEqual(self.db.balance, Coins())
        self.assertEqual(self.db.stats()["lifetime"].earned, Coins(2, 50))
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(
                conn.execute("SELECT amount_d, amount_e FROM withdrawals").fetchall(),
                [(0, 75), (2, 25)],
            )

    def test_failed_withdrawal_record_rolls_back_wallet_debit(self):
        self.db.configure(Rates(1, 100, 1, 1))
        self.complete_map()
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("""
                CREATE TRIGGER reject_record BEFORE INSERT ON withdrawals
                BEGIN SELECT RAISE(ABORT, 'simulated failure'); END
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.withdraw(1, 0)
        self.assertEqual(self.db.balance, Coins(1, 0))

    def test_local_midnight_monday_and_paginated_history(self):
        monday = int(datetime(2026, 12, 14).timestamp())
        today = int(datetime(2026, 12, 16).timestamp())
        self.db.configure(Rates(1, 100, 1, 1))
        self.assertEqual(self.db.stats()["week"], Stats())
        with patch(
            "ledger.time",
            side_effect=[
                monday - 61,
                monday - 1,
                monday - 1,
                monday,
                today - 59,
                today,
                today + 3600,
            ],
        ):
            self.complete_map("Sunday")
            self.complete_map("Monday")
            self.complete_map("Wednesday", collect=False)
            self.assertEqual(
                self.db.stats(),
                {
                    "today": Stats(1, 59, Coins(1, 0)),
                    "week": Stats(2, 60, Coins(2, 0)),
                    "lifetime": Stats(3, 120, Coins(3, 0)),
                },
            )
        self.assertEqual([m.text for m in self.db.history(2)], ["Wednesday", "Monday"])
        self.assertEqual([m.text for m in self.db.history(offset=2)], ["Sunday"])


if __name__ == "__main__":
    unittest.main()

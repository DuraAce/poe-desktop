"""Local journal. Wallet, pending loot and journal entries retain their actual coins."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from random import randint
from time import time
from typing import NamedTuple

from rates import MAX_E, Quote, Rates


class Coins(NamedTuple):
    d: int = 0
    e: int = 0

    def adjusted(self, d: int, e: int, e_per_d: int) -> "Coins":
        """Apply a signed transaction. Only the E remainder needs conversion.

        Python's divmod also gives change from D when more E is spent than held.
        A negative resulting D count indicates an overdraft.
        """
        carry, remainder = divmod(self.e + e, e_per_d)
        return Coins(self.d + d + carry, remainder)


@dataclass(frozen=True)
class State:
    phase: str
    draft: str
    started: int | None
    reward: Coins


@dataclass(frozen=True)
class MapEvent:
    started: int
    ended: int
    text: str
    reward: Coins


@dataclass
class Stats:
    count: int = 0
    seconds: int = 0
    earned: Coins = field(default_factory=Coins)


class Ledger:
    def __init__(self, path: str | Path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path))
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            legacy = self._db.execute(
                "SELECT 1 FROM pragma_table_info('profile') WHERE name='balance'"
            ).fetchone()
            if legacy:
                self._db.execute("ALTER TABLE profile RENAME TO old_profile")
            self._db.execute("""
                CREATE TABLE IF NOT EXISTS profile (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    d_quote TEXT NOT NULL, e_quote TEXT NOT NULL,
                    d_inverse INTEGER NOT NULL DEFAULT 0, e_inverse INTEGER NOT NULL DEFAULT 0,
                    d_view INTEGER NOT NULL DEFAULT 0, e_view INTEGER NOT NULL DEFAULT 0,
                    min_rm TEXT NOT NULL, max_rm TEXT NOT NULL,
                    phase TEXT NOT NULL DEFAULT 'idle',
                    draft TEXT NOT NULL DEFAULT '', started INTEGER,
                    reward_d INTEGER NOT NULL DEFAULT 0, reward_e INTEGER NOT NULL DEFAULT 0,
                    balance_d INTEGER NOT NULL DEFAULT 0 CHECK (balance_d >= 0),
                    balance_e INTEGER NOT NULL DEFAULT 0 CHECK (balance_e >= 0)
                )
            """)
            if legacy:
                self._migrate_wallet()
            self._db.execute("""
                CREATE TABLE IF NOT EXISTS maps (
                    started INTEGER NOT NULL, ended INTEGER NOT NULL, description TEXT NOT NULL,
                    reward_d INTEGER NOT NULL, reward_e INTEGER NOT NULL, e_per_d INTEGER NOT NULL
                )
            """)
            self._db.execute("""
                CREATE TABLE IF NOT EXISTS withdrawals (
                    created INTEGER NOT NULL, amount_d INTEGER NOT NULL, amount_e INTEGER NOT NULL
                )
            """)
            self._db.execute(
                "INSERT OR IGNORE INTO profile (id, d_quote, e_quote, min_rm, max_rm) "
                "VALUES (1, '1', '100', '1', '3')"
            )

    def _migrate_wallet(self):
        # Old journals only knew the total E value. Preserve the last visible split
        # once, including pending rewards and past entries. All DDL runs in one transaction.
        row = self._db.execute(
            "SELECT d_per_rm, e_per_rm, min_rm, max_rm FROM old_profile"
        ).fetchone()
        unit = Rates(*row).e_per_d if row else Rates().e_per_d
        self._db.execute(
            """
            INSERT INTO profile (id, d_quote, e_quote, min_rm, max_rm, phase, draft, started,
                                 reward_d, reward_e, balance_d, balance_e)
            SELECT id, d_per_rm, e_per_rm, min_rm, max_rm, phase, draft, started,
                   reward / :unit, reward % :unit, balance / :unit, balance % :unit
            FROM old_profile
        """,
            {"unit": unit},
        )
        self._db.execute("DROP TABLE old_profile")
        for table, column in (("maps", "reward"), ("withdrawals", "amount")):
            if not self._db.execute(
                "SELECT 1 FROM pragma_table_info(?) WHERE name=?", (table, column)
            ).fetchone():
                continue
            self._db.execute(f"ALTER TABLE {table} RENAME COLUMN {column} TO {column}_e")
            self._db.execute(
                f"ALTER TABLE {table} ADD COLUMN {column}_d INTEGER NOT NULL DEFAULT 0"
            )
            self._db.execute(
                f"UPDATE {table} SET {column}_d={column}_e / ?, {column}_e={column}_e % ?",
                (unit, unit),
            )
            if table == "maps":
                self._db.execute(
                    f"ALTER TABLE maps ADD COLUMN e_per_d INTEGER NOT NULL DEFAULT {unit}"
                )

    def close(self):
        self._db.close()

    @property
    def rates(self) -> Rates:
        d, e, di, ei, low, high = self._db.execute(
            "SELECT d_quote,e_quote,d_inverse,e_inverse,min_rm,max_rm FROM profile"
        ).fetchone()
        return Rates(Quote(d, di), Quote(e, ei), low, high)

    @property
    def directions(self) -> tuple[bool, bool]:
        d, e = self._db.execute("SELECT d_view,e_view FROM profile").fetchone()
        return bool(d), bool(e)

    def configure(self, rates: Rates, directions: tuple[bool, bool] | None = None):
        # The selected input direction can differ from the exact original quote
        # when a user toggles a repeating reciprocal without editing the number.
        d, e = rates.divine, rates.exalted
        views = directions or (d.inverse, e.inverse)
        with self._db:
            self._db.execute(
                "UPDATE profile SET d_quote=?,e_quote=?,d_inverse=?,e_inverse=?,"
                "d_view=?,e_view=?,min_rm=?,max_rm=?",
                (
                    str(d.value),
                    str(e.value),
                    d.inverse,
                    e.inverse,
                    *views,
                    str(rates.min_rm),
                    str(rates.max_rm),
                ),
            )

    @property
    def state(self) -> State:
        phase, draft, started, d, e = self._db.execute(
            "SELECT phase,draft,started,reward_d,reward_e FROM profile"
        ).fetchone()
        return State(phase, draft, started, Coins(d, e))

    @property
    def balance(self) -> Coins:
        return Coins(*self._db.execute("SELECT balance_d,balance_e FROM profile").fetchone())

    @contextmanager
    def _write(self, *phases):
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            state = self.state
            if phases and state.phase not in phases:
                raise ValueError("That action is unavailable in the current map state.")
            yield state

    def set_draft(self, text: str):
        with self._write("idle", "socketed", "running"):
            self._db.execute("UPDATE profile SET draft=?", (text,))

    def socket(self):
        with self._write("idle"):
            self._db.execute("UPDATE profile SET phase='socketed'")

    def start(self):
        with self._write("socketed"):
            self._db.execute("UPDATE profile SET phase='running', started=?", (int(time()),))

    def cancel(self):
        with self._write("socketed", "running"):
            self._db.execute("UPDATE profile SET phase='idle', started=NULL")

    def defeat(self) -> Coins:
        with self._write("running") as state:
            rates = self.rates
            reward = Coins(*rates.split(randint(rates.min_e, rates.max_e)))
            ended = max(int(time()), state.started)
            self._db.execute(
                "INSERT INTO maps (started,ended,description,reward_d,reward_e,e_per_d) "
                "VALUES (?,?,?,?,?,?)",
                (state.started, ended, state.draft, *reward, rates.e_per_d),
            )
            self._db.execute(
                "UPDATE profile SET phase='uncollected', reward_d=?,reward_e=?", reward
            )
            return reward

    def _adjust_balance(self, d, e, unit):
        after = self.balance.adjusted(d, e, unit)
        if after.d < 0:
            raise ValueError("That exceeds your available balance.")
        if after.d > MAX_E:
            raise ValueError("Withdraw some orbs to make room for this balance.")
        self._db.execute("UPDATE profile SET balance_d=?, balance_e=?", after)

    def collect(self) -> Coins:
        with self._write("uncollected") as state:
            self._adjust_balance(*state.reward, self.rates.e_per_d)
            self._db.execute(
                "UPDATE profile SET phase='idle',reward_d=0,reward_e=0,draft='',started=NULL"
            )
            return state.reward

    def withdraw(self, d: int, e: int) -> Coins:
        if any(type(n) is not int or n < 0 for n in (d, e)) or d + e == 0:
            raise ValueError("Enter a positive amount in whole orbs.")
        with self._write():
            unit = self.rates.e_per_d
            spent = Coins().adjusted(d, e, unit)
            if spent.d > MAX_E:
                raise ValueError("The withdrawal is too large.")
            self._adjust_balance(-d, -e, unit)
            self._db.execute(
                "INSERT INTO withdrawals (created, amount_d, amount_e) VALUES (?,?,?)",
                (int(time()), *spent),
            )
            return spent

    def reset_history(self, *, clear_progress: bool = False):
        """Clear journal entries, optionally resetting the wallet and active map too."""
        with self._write():
            self._db.execute("DELETE FROM maps")
            self._db.execute("DELETE FROM withdrawals")
            if clear_progress:
                self._db.execute(
                    "UPDATE profile SET phase='idle', draft='', started=NULL, "
                    "reward_d=0, reward_e=0, balance_d=0, balance_e=0"
                )

    def history(self, limit: int | None = None, offset: int = 0) -> list[MapEvent]:
        rows = self._db.execute(
            "SELECT started, ended, description, reward_d, reward_e FROM maps "
            "ORDER BY rowid DESC LIMIT ? OFFSET ?",
            (-1 if limit is None else limit, offset),
        )
        return [MapEvent(start, end, text, Coins(d, e)) for start, end, text, d, e in rows]

    def stats(self) -> dict[str, Stats]:
        today = datetime.fromtimestamp(time()).replace(hour=0, minute=0, second=0, microsecond=0)
        monday = today - timedelta(days=today.weekday())
        windows = {
            "today": (today.timestamp(), (today + timedelta(days=1)).timestamp()),
            "week": (monday.timestamp(), (monday + timedelta(days=7)).timestamp()),
            "lifetime": (-float("inf"), float("inf")),
        }
        result = {key: Stats() for key in windows}
        # Replay each period in order using the rate recorded at each drop.
        for started, ended, d, e, unit in self._db.execute(
            "SELECT started,ended,reward_d,reward_e,e_per_d FROM maps ORDER BY rowid"
        ):
            for key, (low, high) in windows.items():
                if low <= ended < high:
                    period = result[key]
                    period.count += 1
                    period.seconds += ended - started
                    period.earned = period.earned.adjusted(d, e, unit)
        return result

# Map Device

A 364 × 484 desktop widget for turning chores into timed map runs. It requires Python 3.12 or later. On a fresh checkout, [set up the virtual environment](#fresh-setup-and-tests) first. Drag the title bar to move the widget.

```sh
.venv/bin/python app.py
```

You can also run `source .venv/bin/activate` once in your terminal, then use `python app.py`.

![A sample map, from inserting the keystone to collecting the drop](docs/map-device.webp)

The [map](docs/design.png), [boss defeat](docs/encounter.png), [pickup](docs/loot.png), and [other screens](docs/panels.png) previews use a separate in-memory journal.

## Play a map

1. Enter a task, such as “Footwork training for 20 min.” You can change it until the boss dies.
2. Click the empty slot to insert a keystone. Click the keystone to start the stopwatch.
3. Finish your real-world task and click the boss. The journal records the task, start and end times, elapsed time, and reward.
4. Click any dropped orb to reveal both quantities. The whole pile flies into the strongbox and updates the wallet. Large drops use a few representative sprites.

The curved arrow removes a keystone or lets you abandon a running map without earning a reward. The timer counts elapsed time, including time while the app is closed. Relaunching restores an unfinished map or uncollected drop. If you quit during pickup, click the pile again when you return.

## Wallet and journal

- **Gear** opens reward settings. Click **↔** over each field to switch between orbs per RM and RM per orb. You can choose the direction separately for D and E. The defaults are 1 RM = 1 D = 100 E and 1–3 RM per map. Set the minimum and maximum equal for a fixed reward.
- **Withdraw** lets you enter D and E or use the full balance. Review the amount and remaining balance, then choose **Withdraw Orbs**. This only debits the local wallet. It does not change earned totals.
- **Book** opens stats for today, the current week starting Monday, and all time. Each map counts toward its completion date in local time. Select **History**, then a row to read the full task. Escape or the back arrow returns to the map.

### How exchange rates work

The wallet stores D and E separately. Changing rates leaves your wallet, pending loot, completed maps and stats unchanged. **Only collecting loot or completing a withdrawal converts leftover E to D.** For example, if you have 10 D 90 E and change the rate from 100 E to 10 E per D, you still have 10 D 90 E. If you then withdraw 1 D, the remaining 90 E converts to 9 D and your wallet ends at 18 D 0 E. A preview or a canceled withdrawal never changes the wallet.

![Changing the rate and previewing a withdrawal](docs/exchange.png)

Both directions accept decimals. For example, 2.5 RM per D and 0.025 RM per E give the same rate as 0.4 D and 40 E per RM. The widget saves your original input and selected direction, so switching a repeating decimal back and forth keeps the exact value.

The app rounds E per D to the nearest whole E, with ties rounded up and a minimum of 1 E. At 0.7 D and 50.33 E per RM, the ratio is 71.9 E per D. Every 72 E carries into 1 D, so a 150 E drop gives 2 D 6 E. Each positive whole E amount in the configured RM interval is equally likely. Fixed rewards round to the nearest whole E. Each map records its own drop and carry rate, which the journal uses to total earnings in chronological order.

[See the decimal settings and two-row balance bar for large totals.](docs/balances.png)

## Local data and debug commands

`maps.sqlite3` and `window.ini` live beside `app.py`, even when launched from another directory. The temporary `map-device.lock` prevents a second instance or a reset while the app is running. Close the widget before backing up the journal or running a reset.

The previous version stored only E totals. When it first opens an older journal, the widget uses the last saved rate to preserve the D and E amounts shown at that time. Rates from earlier sessions cannot be recovered from those totals.

| Command | Clears | Keeps |
| --- | --- | --- |
| `.venv/bin/python app.py --reset-history` | Map history, withdrawal records and stats | Balance, task, active map, unclaimed loot and settings |
| `.venv/bin/python app.py --reset-test-data` | History, stats, wallet, task, active map and loot | Reward settings and window position |

Both commands run immediately and exit. They have no undo.

## Fresh setup and tests

With Python 3.12 installed, run these commands from the project folder.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Tests run offscreen using isolated temporary databases.

```sh
.venv/bin/python -m unittest discover -s tests -v
```

To regenerate the screenshots and animated preview, install the optional Pillow library.

```sh
.venv/bin/python -m pip install Pillow
.venv/bin/python tools/preview.py
```

The widget uses the five supplied WebP images alongside an original [single-slot astrolabe](assets/astrolabe.png). The [artwork notes](docs/artwork.md) include the generation prompt.

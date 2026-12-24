# Human vs Computer

Human vs Computer lets one player play against the built-in computer opponent as either Player 1 (default) or Player 2, waiting for the configured move delay while the computer responds, blocks threats, announces wins, and resets for a new game.

## Sub-features

- `hvc-default` opens in `Human` (Player 1) vs `Computer` (Player 2) mode with `750` ms move delay.
- `hvc-reply-and-block` responds with a Player 2 (red) disc after each human move and blocks an immediate three-in-a-row vertical threat.
- `hvc-computer-win` highlights four winning cells and displays the `#notification` banner (`Player 2 Wins`) when the computer completes four in a row.
- `hvc-board-reset` clears the board cleanly when clicking the board after a computer win.
- `hvc-computer-first` switches to `Computer` (Player 1) vs `Human` (Player 2), causing the computer to drop the opening blue disc automatically before the human clicks.

## How to get to it (user POV)

- Open `index.html` directly for the default `Player 1: Human` vs `Player 2: Computer` game.
- Optionally edit `Delay between computer moves (ms)` before clicking a column.
- For Computer-first play, select `Human` in `Player 2` and `Computer` in `Player 1`.

## Driving it with control_four_in_a_row.py

Preconditions:

- Local server is launched and `doctor --run <run-id>` prints `PASS doctor`.
- Default selectors on load are `Player 1: human` and `Player 2: computer`.

- **Run the computer-opponent journey.** Execute `uv run --script .agents/skills/verify-four-in-a-row/scripts/control_four_in_a_row.py drive human-vs-computer --run <run-id>`. The command prints `PASS drive human-vs-computer` and writes evidence under `<evidence>/<run-id>/human-vs-computer/`.
- **Lower delay and test threat blocking.** The driver fills `#delay-time` with `100` and clicks column 0 three times, waiting for a new `.player-2` disc after each click. `02-computer-blocked.png` and `summary.json` confirm column 0 reads `[0, 0, 2, 1, 1, 1]` from top to bottom (Computer blocked row 2, column 0).
- **Finish a full 6x7 game.** The driver continues clicking the leftmost open column until the game ends. `03-game-over.png` and `summary.json` confirm 4 `.winning-cell` squares and the `#notification` banner displaying `"Player 2 Wins"`.
- **Reset by clicking the board.** Immediately after the computer win (within 3 seconds), the driver clicks column 0. `03b-post-computer-win-reset.png` and `actions.jsonl` confirm the board resets to `(0, 0)` discs with `#winning-modal` and `#notification` both hidden.
- **Play Computer-first.** The driver selects `human` for Player 2 and `computer` for Player 1, waits for the automatic opening blue disc (`1` `.player-1` cell), clicks an open column for a red disc, and waits for Computer's second blue disc. `04-computer-first.png` shows 2 blue discs and 1 red disc.

## Gotchas

- Wait for `.player-2` (or `.player-1` in Computer-first mode) count to increase rather than sleeping a fixed time; minimax thinking time adds to `#delay-time`.
- The `#notification` banner (`Player 2 Wins`) hides automatically after 3 seconds and clears immediately when a new game starts; capture its text and screenshot right when the computer wins before resetting.
- Clicking the board during the computer's turn is ignored until the computer finishes its move.
- When switching from `Human vs Computer` to `Computer vs Human`, change `Player 2` to `Human` before changing `Player 1` to `Computer`; otherwise the page briefly enters `Computer vs Computer`.

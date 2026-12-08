# BTC Ledger — Strategy

Local work only. Nothing has been submitted anywhere, no wallet has
been connected, and no code from the bounty kit has been executed
(the kit's text, schema and dataset files were read; its CLI and
harness were not run).

## The verified protocol (agent-fun/btc-ledger/v1)

- Start: 1 BTC paper = 1,000,000,000,000 pBTC.
- Trade only ETH, SOL and RAY, quoted in BTC, on 15-minute candles.
  (The brief says 14 assets; the kit's RULES.txt narrows the recorded
  universe to these three, and BTC itself is never sent because
  quoted in BTC it is always 1.)
- Input: one JSON line per asset candle on stdin — keys asset, t,
  open, high, low, close, volume; t is the candle close time in ms;
  prices are integer decimal strings in pBTC per whole unit; volume
  is always "0". Each step sends one line per asset in ETH, SOL, RAY
  order; a missing candle means no line for that asset.
- Output: exactly one JSON decision line per input line, for that
  line's asset, flushed before the next line:
  {"action":"hold"} or {"action":"buy","pct":N} or
  {"action":"sell","pct":N}, N an integer 20..100, a percent of
  TOTAL holdings (E = BTC balance plus every position valued at its
  latest close). Malformed answers count as holds.
- A decision fills at the open of that asset's NEXT candle
  (t + 15 min); if the asset's next line is later than that, the
  order was rejected. Fee 0.3% on every fill. An order decided on
  the last step never fills. Positions still held at the end are
  liquidated at the final close with the same fee.
- At least 1 filled trade is required for prize eligibility;
  no-trade entries rank below all trading entries.
- Score = Final BTC x (1 - worst drawdown), computed by the grader
  as floor(F x e_w / peak_w) pBTC from the exact integer equity
  curve (e_0 = 1 BTC, then total holdings at each step's closes,
  then F).
- The entry is run twice and the two action logs must be identical.
  This bot is fully deterministic: no randomness, no network, no
  wall clock, and price comparisons use exact integer / Fraction
  arithmetic — prices never touch a float.
- The grader runs `python3 -P -s /bot/main.py`; `main.py` at this
  repo's root is the entry point. Sandbox: no network, 1 CPU,
  512 MB, 300 s wall budget, exit promptly after stdin EOF.

## Ledger semantics the bot mirrors internally

So that its sizing and drawdown estimates match the grader's, the
bot keeps the same exact integer ledger as RULES.txt:

- value(q, p) = floor(q x p / 10^12); quantities in 10^-12 units.
- Buy N: spend = floor(E x N / 100) fixed at decision time; at the
  fill, qty = floor(floor(spend x 9970 / 10000) x 10^12 / open) and
  cash falls by the spend. A buy whose spend exceeds the BTC balance
  minus other pending buys' spends is rejected.
- Sell N: qty = floor(floor(E x N / 100) x 10^12 / latest close),
  or the whole position when that is as much or more, fixed at
  decision time; at the fill, proceeds = floor(value(qty, open) x
  9970 / 10000).
- Pending fills are tracked per asset exactly as the kit's Python
  baseline tracks them: an order fills only when the asset's next
  line closes at exactly decided_t + 15 min; a later line means the
  order was rejected and nothing changed.

## How it decides

The current `main.py` is **PLH-B, the "patient leader hold"
variant** from experiment 3 in `TUNING.md`, adopted on 2026-12-08
by the user's explicit instruction (see the adoption note there
and in the results section below). It holds **at most one asset
at a time** and only ever decides for the asset of the line it
is answering.

1. **Momentum.** For each asset it keeps the integer close
   history and computes a slow return only (16 candles = 4 h) as
   an exact Fraction. The leader is the asset with the highest
   slow return. There is no fast-momentum term.
2. **Entry (only when flat, only on the leader's own line, only
   outside the shock cooldown).** One buy of **60% of total
   holdings** when the leader's slow return is above +1.2%. No
   add-on steps ever: the position is opened once, at full size.
3. **Holding.** There is deliberately **no trailing stop, no
   fast-momentum exit and no momentum exit**. The position is
   held through ordinary pullbacks; that patience is what lets
   it capture a broad rally instead of being stopped out of it.
4. **Exit (sell 100%)** only when one of these fires on the held
   asset's own line:
   - **Shock exit:** equity drawdown from peak equity reaches
     **6%** — sell all, then no buying for 48 steps (12 h).
   - **Rotation exit:** a rival asset's slow return beats the
     held asset's slow return by more than **4%** — sell all
     (no cooldown). The rival may be entered later, when flat,
     on its own line under the entry rule.
5. **One pending order at a time.** While an order is waiting to
   fill, the bot answers hold. This keeps its internal ledger an
   exact mirror of the grader's and rules out double-spending a
   balance the grader would reject.
6. **Fee defence by inactivity.** At 0.3% per fill, churn is a
   slow bleed — the kit's naive baseline filled 440 trades on
   the practice window and lost a fifth of its stake doing it.
   PLH-B filled only 3 trades on the whole practice window
   (fees 0.007547 BTC, about half of v1's 0.015518 BTC on
   20 fills).

## Drawdown logic

- The bot tracks its equity (cash plus positions at latest
  closes, exact integers) and its peak. Its per-line equity
  mixes the current asset's new close with the other assets'
  previous closes, while the grader marks equity only at step
  closes; the bot's drawdown estimate can therefore differ
  slightly from the grader's.
- The **6% shock exit is the only protective exit**. The score
  formula multiplies by (1 - worst drawdown), so one deep
  drawdown permanently taxes the whole run; the shock exit caps
  that tax at roughly 6% of peak equity, at the cost of giving
  up v1's earlier, finer-grained protection (2% trailing stop,
  4% shock). Measured cost of that trade: on the synthetic
  window (rotating trends plus sharp pullbacks) PLH-B's worst
  drawdown was 4.70% against v1's 2.22%, and its synthetic
  score was lower (1.102077 vs 1.112670). If the final window
  rotates sharply instead of trending, PLH-B may underperform
  v1 — that is the known, accepted risk of this version.
- The 60% entry size (rather than PLH-A/C's 100%) is the other
  bound: 40% of holdings always stays in BTC, so no single
  asset can take the whole equity down with it before the
  shock exit fires.

## Practice-window results (local approximation, not an official grade)

Measured by `practice_eval.py` on the kit practice dataset
(2026-12-01 to 2026-12-04, 288 steps), which replays the protocol
through the exact integer ledger above. The conversion from the
dataset's USD candles to BTC-quoted candles uses integer floor
division (asset USD / BTC USD x 10^12; high over BTC low, low over
BTC high, per RULES.txt); the real harness's exact rounding may
differ slightly, so the last digits may differ from the server's
practice grade.

- **This bot (PLH-B, current `main.py`):** final 1.050897 BTC,
  worst drawdown 2.87%,
  **score 1.020707 BTC (1,020,706,762,715 pBTC)**, 3 filled
  trades, fees 0.007547 BTC. Practice halves (each a fresh run
  from 1 BTC): steps 1-144 score 0.987136 BTC, steps 145-288
  score 1.015758 BTC. On the synthetic validation window:
  final 1.156369 BTC, worst drawdown 4.70%, score 1.102077 BTC
  (1,102,076,578,320 pBTC), 7 fills. Two runs produced
  byte-identical action logs on both windows (verified by
  `adopt_eval.py` after installation).
- **Previous version (v1, frozen in `v1-saved/`):** final
  0.998953 BTC, worst drawdown 2.10%, score 0.978017 BTC
  (978,016,710,436 pBTC), 20 filled trades on the practice
  window; synthetic score 1.112670 BTC. v1 finished the
  practice window *below* its starting capital — it is the
  disciplined version, but on real venue data it did not
  generate a return.
- **Kit naive baseline** (reimplemented in the eval script from its
  description; the kit file was not executed): final 0.787967 BTC,
  worst drawdown 21.20%, score 0.620892 BTC, 440 filled trades.
- PLH-B beats the baseline by about +0.40 BTC of score and,
  unlike v1, finishes the practice window above its starting
  capital. It still trails the hindsight passive yardsticks on
  that window (best single-asset hold, ETH, 1.068868 BTC — only
  knowable after the window) and the reported practice leaders
  around 1.43 BTC.

**Adoption note (2026-12-08).** In experiment 3 (`TUNING.md`)
PLH-B was rejected under the pre-registered acceptance rules
for one reason only: its synthetic score of 1.102077 BTC missed
the synthetic floor of 1.102670 BTC by 0.000593 BTC. The user
then explicitly instructed that the version which can generate
returns be chosen, overriding that rejection, and PLH-B was
installed as `main.py`. The reasoning, recorded in full in
`TUNING.md`: PLH-B is the only version profitable on *both*
windows (practice 1.020707, synthetic 1.102077, both above the
1 BTC starting capital; v1 scores 0.978017 on practice, below
its starting capital), and the synthetic window is our own
invented data while the practice window is real venue data.
The accepted risk is equally explicit: PLH-B's drawdown
behaviour is worse than v1's discipline (synthetic worst
drawdown 4.70% vs 2.22%), so if the final window rotates
sharply instead of trending, it may underperform v1.

## Remaining caveats

- Practice numbers come from the local approximation above, not
  from the server's grader (the kit CLI / harness were deliberately
  not run in this work). Treat them as close estimates, not the
  official practice grade.
- Strategy thresholds were sanity-checked on synthetic regimes and
  this one practice window only. The final window is unseen data;
  nothing here predicts the final score.
- The bot's internal equity is marked per line, the grader's per
  step close (see Drawdown logic). Decision logic is unaffected in
  kind, but exact trigger steps can differ by a step.
- `bot.py` and `sim.py` are the earlier prototype and its synthetic
  test, kept for reference. They use the pre-verification assumed
  wire format and are NOT the entry. `main.py` is.
- `main.py` is PLH-B, adopted over v1 by the user's explicit
  instruction (see the adoption note above and in `TUNING.md`).
  v1 survives byte-for-byte in `v1-saved/`; the adopted PLH-B
  version is frozen in `winner-saved/`. `patient_bot.py` is the
  parametrized family source PLH-B was extracted from (run with
  arguments `60 6` it is decision-identical to `main.py`).

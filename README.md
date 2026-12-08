[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/ranggaoktaarmando-design/btc-ledger-entry/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/ranggaoktaarmando-design/btc-ledger-entry/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

# BTC Ledger — entry (local only)

Bot for the make.fun bounty "BTC Ledger: Trade 3 Assets, Keep the
Most BTC", adapted to the verified agent-fun/btc-ledger/v1
protocol. Built and tested locally only: **not submitted**, no
wallet connected, and no code from the bounty kit has been executed
(the kit's protocol schema, rules, baseline source and dataset were
read as text/data only).

See `STRATEGY.md` for how the bot decides, the drawdown logic, the
practice-window numbers and the remaining caveats.

## Files

- `main.py` — **the entry point.** Python 3 standard library only.
  The grader runs it as `python3 -P -s /bot/main.py`. It reads one
  protocol line per asset candle on stdin and answers exactly one
  JSON decision line per input line, flushed before the next line.
  The strategy it runs is **PLH-B ("patient leader hold")**,
  adopted 2026-12-08 by the user's explicit instruction — see
  STRATEGY.md and the adoption note in TUNING.md.
- `STRATEGY.md` — strategy, ledger semantics, drawdown logic,
  practice results, caveats.
- `LICENSE` — MIT.
- `practice_eval.py` — local approximation of the grader for the
  kit practice window (2026-12-01 to 2026-12-04). Replays the
  dataset through `main.py` under the protocol with the exact
  integer ledger from the kit rules, reports final BTC, worst
  drawdown, score and filled trades, checks two runs are
  byte-identical, and scores a reimplementation of the kit's naive
  momentum baseline for comparison.
- `TUNING.md`, `tuning_eval.py` — the pre-registered tuning log
  and its evaluator (synthetic validation window plus passive
  practice baselines). Experiments 1 and 2 (broad-rally tweaks
  of v1) were REJECTED and reverted. In experiment 3 the
  "patient leader hold" family was tested; its PLH-B variant
  was rejected under the pre-registered rules only because its
  synthetic score missed the floor by 0.000593 BTC, and was
  then **adopted as `main.py` by the user's explicit
  instruction** to choose the version that can generate
  returns. See TUNING.md for the full tables and the adoption
  note.
- `patient_bot.py`, `family_eval.py` — the parametrized family
  source of experiment 3 and its evaluator. Run with arguments
  `60 6`, `patient_bot.py` is decision-identical to `main.py`.
- `adopt_eval.py` — post-adoption validation of the installed
  `main.py` (practice full + halves, synthetic, determinism,
  identity against PLH-B as evaluated). All checks PASS.
- `v1-saved/` — the previous v1 `main.py` and its docs, frozen
  byte-for-byte. `winner-saved/` — the adopted PLH-B version,
  frozen the same way.
- `bot.py`, `sim.py` — the earlier prototype and its synthetic-data
  test, kept for reference. They use the pre-verification assumed
  wire format and are not the entry.

## Run the bot

```sh
printf '%s\n' '{"asset":"ETH","t":1796084100000,"open":"35000000000","high":"36000000000","low":"34000000000","close":"35500000000","volume":"0"}' | python3 main.py
# -> {"action":"hold"}
```

Prices in protocol lines are integer decimal strings in pBTC
(10^-12 BTC) per whole unit; decisions are
{"action":"hold"} / {"action":"buy","pct":N} /
{"action":"sell","pct":N} with N an integer 20..100, a percent of
total holdings.

## Run the practice evaluation

```sh
cd ~/workspace/makefun/btc-ledger
python3 practice_eval.py
```

## Practice results (local approximation — NOT an official grade)

Practice window 2026-12-01 to 2026-12-04, 288 steps, from
`practice_eval.py` (USD-to-BTC candle conversion by integer floor
division; the real harness's rounding may differ slightly):

```
Ours (main.py, PLH-B): final 1.050897 BTC,
                      worst drawdown 2.87%,
                      score 1.020707 BTC (1020706762715 pBTC),
                      filled trades 3, fees 0.007547 BTC
Practice halves     : steps 1-144 score 0.987136 BTC,
                      steps 145-288 score 1.015758 BTC
Synthetic window    : final 1.156369 BTC, worst drawdown 4.70%,
                      score 1.102077 BTC (1102076578320 pBTC),
                      filled trades 7
Ours determinism    : BYTE-IDENTICAL action logs over 2 runs
                      (practice and synthetic, via adopt_eval.py)
Previous v1         : practice score 0.978017 BTC (final
                      0.998953 BTC, 20 fills) — frozen in v1-saved/
Kit naive baseline  : final 0.787967 BTC, worst drawdown 21.20%,
                      score 0.620892 BTC (620892344722 pBTC),
                      filled trades 440
Score difference (ours - baseline): about +0.40 BTC
```

PLH-B's strength on this window is return capture with minimal
churn: one 60% entry into the slow-momentum leader, held through
pullbacks, exiting only on a 6% equity shock or a 4% slow-momentum
displacement by a rival — 3 fills against the baseline's 440 and
v1's 20. Its accepted weakness is drawdown behaviour in a
rotating market: on the synthetic window its worst drawdown was
4.70% against v1's 2.22%, and if the final window rotates sharply
it may underperform v1. See STRATEGY.md for the full adoption
note and TUNING.md for every experiment's numbers.

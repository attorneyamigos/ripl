# crypto15 — 15-minute Kalshi crypto combo watcher

A signal relay and truth ledger for same-direction combo setups on
Kalshi's 15-minute crypto markets. **It does not place orders.**

## The thesis it tests

Crypto legs in the same 15-minute window are heavily correlated (alts are
all beta to the same flow). Parlay pricing that multiplies leg prices
assumes independence, so a **same-direction, multi-asset combo** can be
genuinely underpriced: two 40¢ legs multiply to 16%, but at 0.8
correlation the true joint is ~28-30%.

The corollary — proven on real tickets 8/9, where same-direction legs
went 10-for-10 and every contrarian leg missed (0-for-3): **a
mixed-direction leg poisons a ticket.** It needs the market to decouple
within 15 minutes (negatively correlated with its ticket-mates) while
being priced as independent. The watcher therefore only ever alerts
same-side groups. Want both cases? Run two clean opposite tickets, never
a blend.

## What it does

- Polls the public Kalshi API every 5s for live 15-min windows on
  ETH / SOL / XRP / DOGE (BTC excluded — house rule).
- Evaluates each market on both sides. Flags: **momentum legs** (30-47¢
  on their side, risen ≥2¢ over ~20s) and **anchor legs** (50-65¢,
  stable/rising). Ignores asks thinner than 20 contracts.
- When 2+ assets qualify on the **same side** in the same window (with at
  least one momentum leg), pushes an ntfy alert with legs, prices, and
  the product-implied probability — ~1s to your phone.
- Logs every flagged leg (`logs/entries-*.csv`) and its settlement
  (`logs/settlements.csv`).
- `--report` prints the truth table: realized same-side joint hit rate
  vs product-implied. The strategy is real only if that gap clears the
  ~8-15% compounded fees. ~200 settled windows before believing anything.

## Run it (on the Mac — it needs open egress)

```bash
cd ~/Automation/kalshi_lab && git clone https://github.com/attorneyamigos/ripl  # or pull
cd ripl/kalshi-scan/crypto15
NTFY_TOPIC="pick-something-unguessable" python3 watcher.py   # stdlib only, no pip
python3 watcher.py --report                                   # after windows settle
```

Phone side: install the **ntfy** app and subscribe to the same topic.

## Deliberately not included (yet)

Order placement. Manual execution keeps sizing decisions human while the
ledger proves or kills the edge. If ~200+ windows show the joint-vs-
product gap clearing fees, wiring Kalshi's authenticated order API to
these alerts is a small, separate step — opt in then.

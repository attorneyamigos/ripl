#!/usr/bin/env python3
"""Kalshi 15-minute crypto combo watcher.

Watches 15-minute crypto markets, detects same-direction combo setups
(a mid-priced momentum leg + same-direction anchor legs across 2+ assets),
pushes instant phone alerts via ntfy, and logs every flagged window's
entry snapshot + settlement so realized joint hit rates can be measured
against product-implied probabilities.

House rules encoded here, learned from real tickets on 8/9:
  - Same-direction legs went 10-for-10; contrarian legs went 0-for-3.
    Alerts therefore ONLY fire for same-side groups. Mixed-direction
    combos are structurally poisoned (negatively-correlated leg priced
    as independent) and are never suggested.
  - BTC excluded by default (user rule); its regime IS the correlation.

No order placement. This is a signal relay and a truth ledger.

Run:  python3 watcher.py            # watch + alert + log
      python3 watcher.py --report   # joint-vs-product summary from logs

Alerts: install the ntfy app, subscribe to your topic, then
  NTFY_TOPIC="some-unguessable-string" python3 watcher.py
"""
import csv, json, os, sys, time, traceback, urllib.request, urllib.parse
from collections import defaultdict, deque
from datetime import datetime

VERSION = "v3-diag"

# ---------------- config ----------------
API = "https://api.elections.kalshi.com/trade-api/v2"
ASSETS = ["ETH", "SOL", "XRP", "DOGE"]      # BTC deliberately excluded
POLL_SEC = 5
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "")

# Momentum leg: mid-priced and rising (on its own side)
A_MIN, A_MAX = 0.30, 0.47
A_RISE = 0.02                # side-price rise over the lookback
LOOKBACK = 4                 # ticks (~20s at POLL_SEC=5)

# Anchor leg: moderate favorite, stable or rising (on its own side)
B_MIN, B_MAX = 0.50, 0.65
B_MAX_DROP = 0.01

MIN_SIZE = 20                # ignore quotes thinner than this many contracts
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
# ----------------------------------------

def get(path, **params):
    url = f"{API}{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": "aa-crypto15-watcher"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r) or {}

def notify(title, msg):
    print(f"[{datetime.now():%H:%M:%S}] {title}: {msg}", flush=True)
    if not NTFY_TOPIC:
        return
    try:
        req = urllib.request.Request(
            f"https://ntfy.sh/{NTFY_TOPIC}", data=msg.encode(),
            headers={"Title": title, "Priority": "high", "Tags": "zap"})
        urllib.request.urlopen(req, timeout=5)
    except Exception as e:
        print(f"  ntfy failed: {e}", flush=True)

def _ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() if s else 0

def asset_of(t):
    return next((a for a in ASSETS if a in t), "?")

_series_cache = {"t": 0.0, "tickers": []}

def crypto_series():
    """Discover crypto series tickers once, re-check every 10 minutes.
    Kalshi returns null (not []) for empty lists — coerce with `or []`."""
    if _series_cache["tickers"] and time.time() - _series_cache["t"] < 600:
        return _series_cache["tickers"]
    matched, fifteen = [], []
    for cat in ("Cryptocurrency", "Crypto", "Financials"):
        try:
            series = get("/series", category=cat).get("series") or []
        except Exception:
            continue
        for s in series:
            t = s.get("ticker") or ""
            title = (s.get("title") or "").lower()
            if any(a in t for a in ASSETS):
                matched.append(t)
                if "15" in t or "15" in title or \
                        s.get("frequency") in ("15_minutes", "quarter_hourly"):
                    fifteen.append(t)
        if matched:
            break
    tickers = fifteen or matched
    if tickers:
        _series_cache.update(t=time.time(), tickers=tickers)
        print(f"discovered {len(tickers)} crypto series: {', '.join(tickers[:8])}"
              + ("…" if len(tickers) > 8 else ""), flush=True)
    return tickers

def discover_15m_events():
    """Crypto events whose live window closes 3-21 minutes out."""
    events, now = [], time.time()
    for tk in crypto_series():
        try:
            evs = get("/events", series_ticker=tk, status="open",
                      with_nested_markets="true").get("events") or []
        except Exception:
            continue
        for ev in evs:
            mkts = ev.get("markets") or []
            if not mkts:
                continue
            close = min(_ts(m.get("close_time")) for m in mkts)
            if 180 <= close - now <= 1260:
                ev["_close"] = close
                events.append(ev)
    return events

def poll_once(hist):
    """One sweep. Each market is evaluated on BOTH sides:
    YES price = yes_ask (momentum = rising yes),
    NO  price = 1 - yes_bid (momentum = falling yes).
    Returns qualifying legs tagged with their side."""
    legs = []
    for ev in discover_15m_events():
        for m in ev.get("markets") or []:
            tk = m["ticker"]
            ask = float(m.get("yes_ask_dollars") or 0)
            bid = float(m.get("yes_bid_dollars") or 0)
            size = float(m.get("yes_ask_size_fp") or 0)
            if not (0 < ask < 1) or size < MIN_SIZE:
                continue
            h = hist[tk]
            h.append(ask)
            full = len(h) == h.maxlen
            yes_rise = h[-1] - h[0] if full else 0.0
            for side, price, mom in (("YES", ask, yes_rise),
                                     ("NO", round(1 - bid, 2), -yes_rise)):
                typ = None
                if A_MIN <= price <= A_MAX and full and mom >= A_RISE:
                    typ = "A"
                elif B_MIN <= price <= B_MAX and full and mom >= -B_MAX_DROP:
                    typ = "B"
                if typ:
                    legs.append({"type": typ, "side": side, "ticker": tk,
                                 "asset": asset_of(tk), "price": price,
                                 "mom": round(mom, 3), "size": size,
                                 "close": ev["_close"],
                                 "sub": m.get("yes_sub_title", "")})
    return legs

def log_rows(rows):
    os.makedirs(LOG_DIR, exist_ok=True)
    f = os.path.join(LOG_DIR, f"entries-{datetime.now():%Y%m%d}.csv")
    new = not os.path.exists(f)
    fields = ["ts", "type", "side", "ticker", "asset", "price", "mom",
              "size", "close", "sub"]
    with open(f, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        if new:
            w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields} | {"ts": int(time.time())})

def settle_pending():
    """Fetch results for logged tickers whose windows closed."""
    os.makedirs(LOG_DIR, exist_ok=True)
    out = os.path.join(LOG_DIR, "settlements.csv")
    seen = set()
    if os.path.exists(out):
        with open(out) as fh:
            seen = {(r["ticker"], r["side"]) for r in csv.DictReader(fh)}
    pend = {}
    for f in sorted(os.listdir(LOG_DIR)):
        if f.startswith("entries-"):
            with open(os.path.join(LOG_DIR, f)) as fh:
                for r in csv.DictReader(fh):
                    k = (r["ticker"], r["side"])
                    if k not in seen and float(r["close"]) < time.time() - 120:
                        pend[k] = r
    if not pend:
        return
    new = not os.path.exists(out)
    with open(out, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["ticker", "asset", "type", "side",
                                           "entry_price", "result", "hit"])
        if new:
            w.writeheader()
        for (tk, side), r in list(pend.items())[:60]:
            try:
                res = get(f"/markets/{tk}").get("market", {}).get("result", "")
            except Exception:
                continue
            if res in ("yes", "no"):
                w.writerow({"ticker": tk, "asset": r["asset"], "type": r["type"],
                            "side": side, "entry_price": r["price"], "result": res,
                            "hit": int(res.upper() == side)})

def report():
    out = os.path.join(LOG_DIR, "settlements.csv")
    if not os.path.exists(out):
        print("no settlements logged yet"); return
    rows = list(csv.DictReader(open(out)))
    for typ in ("A", "B"):
        sub = [r for r in rows if r["type"] == typ]
        if sub:
            hit = sum(int(r["hit"]) for r in sub)
            avg = sum(float(r["entry_price"]) for r in sub) / len(sub)
            print(f"leg {typ}: {hit}/{len(sub)} ({hit/len(sub):.0%}) vs avg entry {avg:.0%}")
    # same-side multi-asset groups per window = the combo truth table
    bywin = defaultdict(list)
    for r in rows:
        win = r["ticker"].rsplit("-", 1)[0].rsplit("H", 1)[-1]
        bywin[(win, r["side"])].append(r)
    combos = [v for v in bywin.values()
              if len({x["asset"] for x in v}) >= 2]
    if combos:
        allhit = sum(all(int(x["hit"]) for x in c) for c in combos)
        prod = sum(_prod([float(x["entry_price"]) for x in c]) for c in combos) / len(combos)
        print(f"same-side combos: {allhit}/{len(combos)} all-hit "
              f"({allhit/len(combos):.0%}) vs product-implied {prod:.0%}")
        print("  ^ the correlation edge is this gap, minus ~8-15% compounded fees")
    else:
        print("no multi-asset same-side windows settled yet")

def _prod(xs):
    p = 1.0
    for x in xs:
        p *= x
    return p

def main():
    if "--report" in sys.argv:
        report(); return
    print(f"watcher {VERSION} — 15m crypto ({', '.join(ASSETS)}) poll={POLL_SEC}s "
          f"ntfy={'ON:' + NTFY_TOPIC if NTFY_TOPIC else 'OFF (set NTFY_TOPIC)'}",
          flush=True)
    hist = defaultdict(lambda: deque(maxlen=LOOKBACK))
    alerted, last_settle = set(), 0.0
    while True:
        try:
            legs = poll_once(hist)
            if legs:
                log_rows(legs)
            groups = defaultdict(list)
            for l in legs:
                groups[(int(l["close"]), l["side"])].append(l)
            for (close, side), g in groups.items():
                assets = {l["asset"] for l in g}
                key = (close, side, tuple(sorted(l["ticker"] for l in g)))
                # same-side only, 2+ assets, at least one momentum leg
                if len(assets) >= 2 and any(l["type"] == "A" for l in g) \
                        and key not in alerted:
                    alerted.add(key)
                    mins = int((close - time.time()) / 60)
                    desc = " + ".join(
                        f"{l['asset']} {side} @{l['price']:.2f}"
                        f"{'↑' if l['type'] == 'A' else ' anchor'}" for l in g)
                    notify(f"COMBO {side} · {mins}m left",
                           f"{desc} | product {_prod([l['price'] for l in g]):.0%}"
                           f" | same-regime, correlated joint runs higher")
            if time.time() - last_settle > 300:
                settle_pending(); last_settle = time.time()
        except KeyboardInterrupt:
            break
        except Exception:
            traceback.print_exc()
        time.sleep(POLL_SEC)

if __name__ == "__main__":
    main()

# Kalshi Morning Temperature Scan

Daily sweep of Kalshi high-temperature markets vs. NWS data. Finds buckets whose
market price diverges from an NWS-grounded fair value. Runs ~6:00 AM PT, before
the heat of the day, when overnight NWS grid updates are fresh.

## Network path

The remote-session container blocks kalshi.com and api.weather.gov directly.
Fetch everything through the **Zapier MCP → "Webhooks by Zapier" → GET action**
(already enabled on the account). It runs on Zapier's servers with open egress.
Large JSON responses get saved to a local file by the harness — parse with python.

## Markets: daily high-temp series

Event ticker = `{SERIES}-{YY}{MON}{DD}` (e.g. `KXHIGHTLV-26AUG09`).
Fetch: `GET https://api.elections.kalshi.com/trade-api/v2/events?series_ticker={SERIES}&status=open&with_nested_markets=true`

| City | Series | Station | NWS hourly grid | CLI calibration (yesterday's actual) |
|---|---|---|---|---|
| Las Vegas | KXHIGHTLV | KLAS | VEF/121,94 | product.php?site=VEF&product=CLI&issuedby=LAS |
| Phoenix | KXHIGHTPHX | KPHX | PSR/161,57 | site=PSR&issuedby=PHX |
| Austin (Bergstrom) | KXHIGHAUS | KAUS | EWX/159,88 | site=EWX&issuedby=AUS |
| Denver | KXHIGHDEN | KDEN | BOU/75,66 | site=BOU&issuedby=DEN |
| Chicago (Midway) | KXHIGHCHI | KMDW | LOT/72,69 | site=LOT&issuedby=MDW |
| NYC (Central Park) | KXHIGHNY | KNYC | OKX/34,45 | site=OKX&issuedby=NYC |
| Miami | KXHIGHMIA | KMIA | MFL/106,51 | site=MFL&issuedby=MIA |

NWS hourly: `GET https://api.weather.gov/gridpoints/{GRID}/forecast/hourly`
(send a User-Agent header). Current obs: `GET https://api.weather.gov/stations/{STN}/observations/latest`.
CLI reports: `GET https://forecast.weather.gov/product.php?...&format=txt&version=1&glossary=0`
— the latest issue (early AM local) contains **yesterday's** official max/min.

## Fair-value method

1. **Grid peak**: max hourly temp for today from the NWS grid; note the hour it
   occurs and PoP (storm chance) around/before that hour.
2. **Calibrate**: yesterday's CLI actual max vs. what a naive grid read would
   have said. Persistent airmass + big positive miss yesterday → shade today's
   center warm. Also compare current pre-dawn obs to the grid's same-hour value
   (warm/dry start = upside; moisture surge/dewpoint climbing = downside cap).
3. **Yesterday-analog anchor** (see below — preferred once obs exist).
4. **Distribution** around the blended center C (roughly): C−2: 5%, C−1: 15%,
   C: 35%, C+1: 25%, C+2: 13%, C+3: 5%, tails 2%. Skew DOWN when storms are
   likely before/at the peak hour (convective cap); skew UP on clear/dry
   warm-start days in the desert cities (KLAS/KPHX/KDEN verify above grid
   routinely; Miami runs ~+1-2 vs. grid on sea-breeze days — the market usually
   prices that bias in, so demand extra evidence before fading it).
5. Map to the event's buckets, compare to yes bid/ask mid.

### The yesterday-analog anchor

The single most reliable estimator once the day is underway:

```
today's settle  ≈  yesterday's SETTLED value  +  (today's obs − yesterday's obs
                                                  at the SAME clock time)
```

Take the delta from the precise hourly obs (the `:51`/`:53`/`:56` readings that
carry decimals), not from a whole-morning average. Yesterday's settled value
comes from the prior day's event — `GET /events/{SERIES}-{YY}{MON}{DD}` returns
`expiration_value` on every settled market.

Why not average the morning: most stations report whole °C in the 5-minute feed,
so consecutive obs jump in 1.8°F steps. Averaging those quantized steps produces
a delta that looks precise and isn't; a single 5-minute blip can swing it a full
bucket. Matched-clock-time on the precise obs is stable.

### Trap: the obs feed under-reads the settlement

Kalshi settles on The Weather Company, which tracks the official ASOS daily-max
sensor — **not** the sampled obs you read from `/observations`. The sampled feed
misses brief peaks and quantizes to whole °C, so it reads LOW:

| Station | 8/28 feed peak | 8/28 settled | gap |
|---|---|---|---|
| KLAS | 105.8°F | **107** | −1.2 |
| KDEN | 93.9°F | **95** | −1.1 |
| KPHX | 111.9°F | **112** | −0.1 |
| KAUS | 102.2°F | **102** | +0.2 |

Never read the feed max as the day's max. TWC and the NWS CLI report agreed
exactly on 8/28 for LAS (both 107), so CLI remains a good settlement proxy —
the sampled obs feed is not.

## Running the scan late

The 6:00 AM PT slot exists so every city still has its full climb ahead. Run it
midday and the board splits:

- **Eastern cities are at or past peak.** Their weather is decided, but their
  books have not finished converging — a locked outcome can still sit at 82-88¢
  because capital is tied up until the next morning's settlement. That is a
  carry trade, not a forecast edge; price it off the fee-adjusted breakeven
  (`0.07 × P × (1−P)` per contract) and say so on the card.
- **Western cities still have 2-4 hours of climb.** The analog anchor works
  normally there.

A useful cross-check: compare how far two equally-decided books have converged.
On 8/29 Miami's locked bucket was 93.5¢ while NYC's equally-locked bucket was
82.5¢ — that spread is the lag, and it is the edge.

## Alert rule

Flag any bucket where |fair − mid| ≥ 10¢ AND the playable side has a real book
(ask size ≥ ~20 contracts, spread ≤ 3¢). Lead the final summary with either
`EDGE:` and the top plays (ticker, side, price, fair, one-line reason), or
`No edges ≥10¢ today.` — the completion summary is what reaches the phone.

## Known reference points (2026-08-29)

- Settled: LV **107**, PHX **112**, DEN **95**, AUS **102** on 8/28.
- 8/29 midday call via the analog anchor, all four western cities landed on the
  market's own favorite — LV 105.2 (mkt 105-106 @68¢), PHX 112.0 (mkt 112-113
  @60¢), DEN ~91 (mkt split 90-91 @44 / 92-93 @41), AUS ~99 (mkt 99-100 @69¢).
  When the anchor agrees with the book, there is no trade; that is the common
  case and the scan should say so quickly rather than manufacturing an edge.
- The one 8/29 edge was NYC `KXHIGHNY-26AUG29-T79` (≤78°) at 84¢ against ~98¢
  fair: Central Park had already peaked at 75.0°F at 1:51 PM ET and was falling.
  It converged to 88¢ within 15 minutes, so late-day carry decays fast — quote
  it with size and a pull time, and expect the entry to move while you type.
- Beware the single-obs blip. KLAS at 12:05 PDT read 102.2°F, identical to
  yesterday's 12:05, which briefly argued for a 107 repeat and a 3¢ lottery
  ticket on 107-108. The precise hourly obs showed today running 1.8°F BEHIND —
  the 12:05 match was one quantized 5-minute sample crossing a °C boundary.

## Known reference points (2026-08-09)

- KLAS 113° on 8/8 (min 90) while the grid said ~110 for 8/9 → grid ran ~3 low
  in that airmass; the 112-113 bucket was 11¢ against ~25-30% fair.
- Markets already price desert overshoot some days (PHX 112-113 was 50¢ after
  a 113 verify) — the edge is when the market does NOT carry recent
  verification into today, not the overshoot itself.
- Books are thin pre-7AM ET; quote prices with size, and note they move fast.

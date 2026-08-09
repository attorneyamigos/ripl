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
3. **Distribution** around the blended center C (roughly): C−2: 5%, C−1: 15%,
   C: 35%, C+1: 25%, C+2: 13%, C+3: 5%, tails 2%. Skew DOWN when storms are
   likely before/at the peak hour (convective cap); skew UP on clear/dry
   warm-start days in the desert cities (KLAS/KPHX/KDEN verify above grid
   routinely; Miami runs ~+1-2 vs. grid on sea-breeze days — the market usually
   prices that bias in, so demand extra evidence before fading it).
4. Map to the event's buckets, compare to yes bid/ask mid.

## Alert rule

Flag any bucket where |fair − mid| ≥ 10¢ AND the playable side has a real book
(ask size ≥ ~20 contracts, spread ≤ 3¢). Lead the final summary with either
`EDGE:` and the top plays (ticker, side, price, fair, one-line reason), or
`No edges ≥10¢ today.` — the completion summary is what reaches the phone.

## Known reference points (2026-08-09)

- KLAS 113° on 8/8 (min 90) while the grid said ~110 for 8/9 → grid ran ~3 low
  in that airmass; the 112-113 bucket was 11¢ against ~25-30% fair.
- Markets already price desert overshoot some days (PHX 112-113 was 50¢ after
  a 113 verify) — the edge is when the market does NOT carry recent
  verification into today, not the overshoot itself.
- Books are thin pre-7AM ET; quote prices with size, and note they move fast.

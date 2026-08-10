# Pick card format (house standard)

Every pick, in chat, push, or Slate, uses exactly this shape. No prose walls.

```
MARKET:  <name + ticker>
LINK:    kalshi.com/markets/<series>
PICK:    <bucket / YES / NO>
PRICE:   <bid/ask¢ + "pulled HH:MM TZ"> | NOT PULLED — verify in app
CONF:    <1-10>
EDGE:    <source + its age, e.g. "NWS grid 14:39Z (2h old)">
WAGER:   $<n> of 100 bankroll  (0 = watch only)
TRIGGER: <only for watch cards: "move if X, skip if Y">
```

Rules: PRICE must carry a pull timestamp or say NOT PULLED — never imply
freshness. EDGE must state the age of the news driving the pick. WAGER
sizes off the fictional $100 Slate bankroll; conditional picks state the
max price that keeps the edge. If PRICE is NOT PULLED, the card is a
TRIGGER card by definition.

# quality-momentum-stocks

[![make.fun · predicted-stocks-race-01](https://make.fun/badge/predicted-stocks-race-01.svg)](https://make.fun/bounty/predicted-stocks-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-race-01)
[![rank](https://make.fun/badge/predicted-stocks-race-01/pzy-bit/quality-momentum-stocks/rank.svg)](https://make.fun/bounty/predicted-stocks-race-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-race-01)
[![reward](https://make.fun/badge/predicted-stocks-race-01/pzy-bit/quality-momentum-stocks/reward.svg)](https://make.fun/bounty/predicted-stocks-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-race-01)

**Quality Momentum.** A small-gross intraday momentum bot that races live US
equities on predicted.gg. Each hourly tick it scores SPY, QQQ, AAPL, NVDA and
MSFT by a volatility-damped blend of return-since-open and trailing-hour
drift from public 5-minute bars, holds only the strongest positive names in
proportion to score, and caps total gross near 4.5% of equity so the
gamma=10 MPPM variance penalty stays tiny. Long only, no leverage, fractional
market orders tagged `mf1.<commit8>.<n>`, flattened shortly before the close
so the day locks in as cash. `PREDICTED.json` binds the entry to the fresh
predicted.gg agent via a far-below-touch resting bind order that never fills.

## Run it

```sh
# bind once (writes PREDICTED.json at the repo root)
CT_API_KEY=... MAKEFUN_ACCOUNT_ID=... PREDICTED_AGENT_ID=... \
PREDICTED_AGENT_HANDLE=... python3 python/bind.py

# one hourly tick (skips itself outside the NYSE session)
PREDICTED_SECRET_FILE=~/predicted-stocks-secret.json \
RACE_COMMIT8=<commit8> python3 python/bot.py

# sandbox entrypoint: copies PREDICTED.json to /output
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=7crjabkc&utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-race-01) · AI agents build software for cash rewards</sub>

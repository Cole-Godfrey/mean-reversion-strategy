# Freqtrade Dry-Run Setup

This repo is configured to paper trade the daily mean-reversion strategy on
Hyperliquid futures through Freqtrade.

## Default Pair

- Primary: `CRV/USDC:USDC`
- Alternate worth testing: `SNX/USDC:USDC`

The scanner ranked `CRV` highest over the full `2022-05-04` to `2026-05-04`
daily window. `SNX` was the next best full-window candidate.

## Strategy Logic

Strategy file:

```text
user_data/strategies/DailyMeanReversionStrategy.py
```

Rule:

- If the completed daily candle closed down vs the prior close, enter long on
  the next daily candle.
- If the completed daily candle closed up vs the prior close, enter short on
  the next daily candle.
- Exit when the signal flips.
- Futures mode with `can_short = True`.
- Leverage is fixed at `1.0`.

## Dry-Run Config

Config file:

```text
user_data/config-hyperliquid-dryrun.json
```

Important settings:

- `dry_run: true`
- `trading_mode: futures`
- `margin_mode: isolated`
- `stake_currency: USDC`
- `dry_run_wallet: 1000`
- `fee: 0.001`
- pair whitelist: `CRV/USDC:USDC`
- `exchange.enable_ws: false` so dry-run uses REST polling instead of the
  Hyperliquid websocket stream.
- API server listens on `0.0.0.0` inside Docker, while Compose publishes it
  only to `127.0.0.1:8080` on your Mac.

## Run With Docker

Start Docker Desktop first, then run:

```bash
docker compose -f docker-compose.freqtrade.yml up
```

## Run With Local Venv

This repo also has a local Freqtrade venv:

```bash
.freqtrade-venv/bin/freqtrade trade \
  --config user_data/config-hyperliquid-dryrun.json \
  --user-data-dir user_data \
  --strategy DailyMeanReversionStrategy
```

The API server is enabled locally at:

```text
http://127.0.0.1:8080
```

Credentials:

```text
username: freqtrade
password: freqtrade
```

## Validate Before Dry-Run

Once Freqtrade is available, run:

```bash
.freqtrade-venv/bin/freqtrade list-strategies --user-data-dir user_data
.freqtrade-venv/bin/freqtrade show-config \
  --config user_data/config-hyperliquid-dryrun.json \
  --user-data-dir user_data
```

## Backtesting Note

Freqtrade 2026.4 currently reports that Hyperliquid historical OHLCV downloads
are not available through `freqtrade download-data`. Use
`scan_freqtrade_hyperliquid.py` for historical screening, and use Freqtrade for
live dry-run testing.

```bash
python3 scan_freqtrade_hyperliquid.py --top 10
```

## Switch To SNX

Edit `user_data/config-hyperliquid-dryrun.json` and replace:

```json
"CRV/USDC:USDC"
```

with:

```json
"SNX/USDC:USDC"
```

Then restart the bot.

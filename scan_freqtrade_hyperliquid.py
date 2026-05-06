from __future__ import annotations

import argparse
import datetime as dt
import json
import time
import urllib.error
import urllib.request

import numpy as np
import pandas as pd


HYPERLIQUID_INFO_URL = "https://api.hyperliquid.xyz/info"
TRADING_DAYS_PER_YEAR = 365
DEFAULT_FEE_RATE = 0.001
DEFAULT_STARTING_EQUITY = 10.0


def parse_date(value: str, *, end_of_day: bool = False) -> dt.datetime:
    date = dt.date.fromisoformat(value)
    if end_of_day:
        return dt.datetime(
            date.year,
            date.month,
            date.day,
            23,
            59,
            59,
            999000,
            tzinfo=dt.timezone.utc,
        )
    return dt.datetime(date.year, date.month, date.day, tzinfo=dt.timezone.utc)


def post_info(payload: dict[str, object], *, retries: int = 8) -> object:
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            request = urllib.request.Request(
                HYPERLIQUID_INFO_URL,
                data=json.dumps(payload).encode(),
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "Mozilla/5.0",
                },
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code == 429:
                time.sleep(min(2**attempt, 20))
                continue
            raise
    if last_error:
        raise last_error
    raise RuntimeError("Hyperliquid request failed without an exception.")


def fetch_universe() -> list[str]:
    payload = post_info({"type": "meta"})
    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected meta response: {payload!r}")
    return [item["name"] for item in payload.get("universe", [])]


def fetch_candles(symbol: str, start_ms: int, end_ms: int) -> list[dict[str, object]]:
    payload = {
        "type": "candleSnapshot",
        "req": {
            "coin": symbol,
            "interval": "1d",
            "startTime": start_ms,
            "endTime": end_ms,
        },
    }
    data = post_info(payload)
    if not isinstance(data, list):
        raise RuntimeError(f"Unexpected candle response for {symbol}: {data!r}")
    return data


def sharpe_ratio(returns: pd.Series) -> float:
    std = returns.std()
    if pd.isna(std) or std == 0:
        return float("nan")
    return float(returns.mean() / std * np.sqrt(TRADING_DAYS_PER_YEAR))


def analyze(
    symbol: str,
    candles: list[dict[str, object]],
    *,
    fee_rate: float,
    starting_equity: float,
) -> dict[str, object]:
    df = pd.DataFrame(candles)
    if df.empty:
        raise ValueError(f"No candles for {symbol}")

    df["date"] = pd.to_datetime(df["t"], unit="ms", utc=True).dt.date.astype(str)
    df["datetime"] = pd.to_datetime(df["t"], unit="ms", utc=True)
    df["c"] = pd.to_numeric(df["c"], errors="coerce")

    df["close_log_return"] = np.log(df["c"] / df["c"].shift())
    df["close_log_return_lag_1"] = df["close_log_return"].shift()
    df["close_log_return_dir_lag_1"] = df["close_log_return_lag_1"].map(
        lambda value: 1 if value > 0 else -1
    )
    df["signal"] = -1 * df["close_log_return_dir_lag_1"]
    df["trade_log_return"] = df["signal"] * df["close_log_return"]
    df["turnover"] = df["signal"].diff().abs().fillna(0)
    df["fee_log_cost"] = df["turnover"] * -np.log1p(-fee_rate)
    df["net_trade_log_return"] = df["trade_log_return"] - df["fee_log_cost"]

    gaps = int(((df["datetime"].diff().dt.days.fillna(1)) != 1).sum())
    return {
        "symbol": symbol,
        "freqtrade_hyperliquid_pair": f"{symbol}/USDC:USDC",
        "rows": len(df),
        "start": str(df["date"].iloc[0]),
        "end": str(df["date"].iloc[-1]),
        "gaps": gaps,
        "sharpe_before_fees": sharpe_ratio(df["trade_log_return"]),
        "sharpe_after_fees": sharpe_ratio(df["net_trade_log_return"]),
        "final_equity_after_fees": float(
            starting_equity * np.exp(df["net_trade_log_return"].fillna(0).sum())
        ),
        "turnover": float(df["turnover"].sum()),
        "win_rate": float((df["trade_log_return"] > 0).mean()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scan Hyperliquid futures pairs usable from Freqtrade dry-run."
    )
    parser.add_argument("--start", default="2022-05-04")
    parser.add_argument("--end", default="2026-05-04")
    parser.add_argument("--fee-rate", type=float, default=DEFAULT_FEE_RATE)
    parser.add_argument("--starting-equity", type=float, default=DEFAULT_STARTING_EQUITY)
    parser.add_argument("--min-rows", type=int, default=1460)
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--include-short-history", action="store_true")
    args = parser.parse_args()

    start = parse_date(args.start)
    end = parse_date(args.end, end_of_day=True)
    start_ms = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)

    rows = []
    for symbol in fetch_universe():
        candles = fetch_candles(symbol, start_ms, end_ms)
        if candles:
            rows.append(
                analyze(
                    symbol,
                    candles,
                    fee_rate=args.fee_rate,
                    starting_equity=args.starting_equity,
                )
            )
        time.sleep(0.25)

    report = pd.DataFrame(rows)
    filtered = report[report["gaps"] == 0]
    if not args.include_short_history:
        filtered = filtered[
            (filtered["rows"] >= args.min_rows)
            & (filtered["start"] == args.start)
            & (filtered["end"] == args.end)
        ]

    filtered = filtered.sort_values("sharpe_after_fees", ascending=False)
    print(filtered.head(args.top).to_string(index=False))


if __name__ == "__main__":
    main()

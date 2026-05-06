from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


TRADING_DAYS_PER_YEAR = 365
DEFAULT_FEE_RATE = 0.001
DEFAULT_STARTING_EQUITY = 10.0


def sharpe_ratio(returns: pd.Series) -> float:
    std = returns.std()
    if pd.isna(std) or std == 0:
        return float("nan")
    return float(returns.mean() / std * np.sqrt(TRADING_DAYS_PER_YEAR))


def analyze_file(
    path: Path,
    *,
    fee_rate: float,
    starting_equity: float,
) -> dict[str, object]:
    df = pd.read_csv(path)
    if "c" not in df.columns:
        raise ValueError(f"{path} is missing close column 'c'")

    df["c"] = pd.to_numeric(df["c"], errors="coerce")
    df["close_log_return"] = np.log(df["c"] / df["c"].shift())
    df["close_log_return_lag_1"] = df["close_log_return"].shift()
    df["close_log_return_dir_lag_1"] = df["close_log_return_lag_1"].map(
        lambda x: 1 if x > 0 else -1
    )
    df["signal"] = -1 * df["close_log_return_dir_lag_1"]
    df["trade_log_return"] = df["signal"] * df["close_log_return"]

    df["turnover"] = df["signal"].diff().abs().fillna(0)
    df["fee_log_cost"] = df["turnover"] * -np.log1p(-fee_rate)
    df["net_trade_log_return"] = df["trade_log_return"] - df["fee_log_cost"]

    net_cum_log_return = df["net_trade_log_return"].fillna(0).sum()
    final_equity = starting_equity * np.exp(net_cum_log_return)

    symbol = str(df["s"].iloc[0]) if "s" in df.columns and len(df) else path.stem
    return {
        "symbol": symbol,
        "file": path.name,
        "start": str(df["t"].iloc[0]) if "t" in df.columns and len(df) else "",
        "end": str(df["t"].iloc[-1]) if "t" in df.columns and len(df) else "",
        "rows": len(df),
        "sharpe_before_fees": sharpe_ratio(df["trade_log_return"]),
        "sharpe_after_fees": sharpe_ratio(df["net_trade_log_return"]),
        "final_equity_after_fees": float(final_equity),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the notebook mean-reversion strategy across daily coin CSVs."
    )
    parser.add_argument(
        "files",
        nargs="*",
        type=Path,
        help="CSV files to analyze. Defaults to all *-1d.csv files in the current directory.",
    )
    parser.add_argument("--fee-rate", type=float, default=DEFAULT_FEE_RATE)
    parser.add_argument("--starting-equity", type=float, default=DEFAULT_STARTING_EQUITY)
    args = parser.parse_args()

    files = args.files or sorted(Path(".").glob("*-1d.csv"))
    if not files:
        raise SystemExit("No CSV files found.")

    results = [
        analyze_file(path, fee_rate=args.fee_rate, starting_equity=args.starting_equity)
        for path in files
    ]
    report = pd.DataFrame(results)
    report = report.sort_values("symbol").reset_index(drop=True)

    display = report.copy()
    display["sharpe_before_fees"] = display["sharpe_before_fees"].map("{:.4f}".format)
    display["sharpe_after_fees"] = display["sharpe_after_fees"].map("{:.4f}".format)
    display["final_equity_after_fees"] = display["final_equity_after_fees"].map(
        "${:.2f}".format
    )
    print(display.to_string(index=False))


if __name__ == "__main__":
    main()

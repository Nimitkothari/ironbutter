#!/usr/bin/env python3
"""
9:20 AM Credit Spread Strategy - Backtester
============================================
Backtests the strategy on historical NIFTY data.

Strategy Logic (from STRATEGY.md):
  - Gap UP (>50 pts):   Put Credit Spread (expect pullback)
  - Gap DOWN (<-50 pts): Call Credit Spread (expect bounce)
  - Flat (±50 pts):     Put Credit Spread (default)

Uses EOD data: Open ~ 9:20 entry, Close ~ 3:15 exit
Data: yfinance (NIFTY index) + nsefin (FNO bhavcopy for options)

Usage:
    python3 backtest.py                    # Default: last 1 year
    python3 backtest.py --start 2024-01-01 --end 2024-12-31
    python3 backtest.py --years 2          # Backtest 2 years
"""

import argparse
import logging
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

# Add script dir for imports
sys.path.insert(0, str(Path(__file__).parent))

# Suppress yfinance "possibly delisted" / "Failed download" messages
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

# Configuration (must match straddle_920.py)
QUANTITY = 65  # 1 lot NIFTY
GAP_THRESHOLD = 50
HEDGE_DISTANCE = 150
STOP_LOSS_PERCENT = 50
STRIKE_STEP = 50


def get_atm_strike(spot_price):
    """Round spot price to nearest strike."""
    return int(round(spot_price / STRIKE_STEP) * STRIKE_STEP)


def determine_spread_type(current_price, previous_close):
    """Determine Put or Call spread based on gap."""
    gap = current_price - previous_close
    if gap > GAP_THRESHOLD:
        return 'PUT', gap
    elif gap < -GAP_THRESHOLD:
        return 'CALL', gap
    else:
        return 'PUT', gap


def get_nearest_expiry(trade_date):
    """Get nearest Thursday (weekly expiry) on or after trade date."""
    # Thursday = weekday 3
    days_ahead = (3 - trade_date.weekday()) % 7
    if days_ahead == 0:
        return trade_date
    return trade_date + timedelta(days=days_ahead)


def fetch_nifty_data(start_date, end_date):
    """Fetch NIFTY index OHLC from Yahoo Finance."""
    import yfinance as yf
    data = yf.download('^NSEI', start=start_date, end=end_date, progress=False, auto_adjust=True)
    if data is None or data.empty:
        return None
    # Flatten multi-level columns if present
    if isinstance(data.columns, __import__('pandas').MultiIndex):
        data.columns = data.columns.get_level_values(0)
    return data


def fetch_options_for_date(dt):
    """Fetch NIFTY options from nsefin FNO bhavcopy for a given date."""
    import nsefin
    nse = nsefin.NSEClient()
    try:
        fo = nse.get_fno_bhav_copy(datetime.combine(dt, datetime.min.time()))
        if fo is None or fo.empty:
            return None
        # NIFTY index options (IDO = Index Options)
        opts = fo[(fo['symbol'] == 'NIFTY') & (fo['category'] == 'IDO')]
        return opts
    except Exception:
        return None


def get_option_prices(opts_df, strike, right, expiry_date):
    """Get open and close for a specific option from FNO bhavcopy."""
    if opts_df is None or opts_df.empty:
        return None, None
    expiry_str = str(expiry_date)[:10] if expiry_date else ''
    sub = opts_df[
        (opts_df['strike'] == float(strike)) &
        (opts_df['right'] == right)
    ]
    if sub.empty:
        return None, None
    # Find matching expiry
    for _, r in sub.iterrows():
        ex = r.get('expiry')
        ex_str = ex.strftime('%Y-%m-%d') if hasattr(ex, 'strftime') else str(ex)[:10]
        if ex_str == expiry_str:
            o = r.get('open') or r.get('last') or 0
            c = r.get('close') or r.get('last') or 0
            if o == 0:
                o = c
            return float(o), float(c)
    # Use nearest expiry (smallest >= trade date)
    r = sub.iloc[0]
    o = r.get('open') or r.get('last') or 0
    c = r.get('close') or r.get('last') or 0
    if o == 0:
        o = c
    return float(o), float(c)


def run_backtest(start_date, end_date, verbose=False, llm_filter=None):
    """Run backtest over the date range. llm_filter: None=off, 'avoid'=skip AVOID, 'strict'=skip AVOID+CAUTION."""
    import pandas as pd

    try:
        import yfinance as yf
        import nsefin
    except ImportError as e:
        print("ERROR: Install required packages: pip install yfinance nsefin pandas")
        print(f"  {e}")
        return None

    if llm_filter:
        env_path = Path(__file__).parent / '.env'
        if env_path.exists():
            from dotenv import load_dotenv
            load_dotenv(env_path)

    print("=" * 60)
    print("9:20 AM CREDIT SPREAD - BACKTEST")
    print("=" * 60)
    print(f"Period: {start_date} to {end_date}")
    print(f"Gap threshold: ±{GAP_THRESHOLD} pts | Hedge: {HEDGE_DISTANCE} pts")
    if llm_filter == 'avoid':
        print("LLM filter: AVOID (skipping days rated AVOID)")
    elif llm_filter == 'strict':
        print("LLM filter: STRICT (skipping days rated AVOID or CAUTION)")
    print("=" * 60)

    # Fetch NIFTY index data
    print("\nFetching NIFTY index data (yfinance)...")
    nifty = fetch_nifty_data(start_date, end_date)
    if nifty is None or nifty.empty:
        print("ERROR: Could not fetch NIFTY data.")
        return None
    print(f"  Fetched {len(nifty)} days")

    # Normalize column names (yfinance can return different formats)
    nifty = nifty.copy()
    if 'Open' not in nifty.columns and len(nifty.columns) > 0:
        cols = {c: c.strip() for c in nifty.columns}
        nifty.columns = [cols.get(c, c) for c in nifty.columns]

    results = []
    llm_skipped = 0
    trading_days = nifty.index.tolist()
    opts_cache = {}  # Cache FNO data per date

    for i, trade_date in enumerate(trading_days):
        if isinstance(trade_date, (pd.Timestamp, datetime)):
            dt = trade_date.date() if hasattr(trade_date, 'date') else trade_date
        else:
            dt = trade_date

        # Skip weekends
        if dt.weekday() >= 5:
            continue

        # Get NIFTY prices
        row = nifty.loc[trade_date]
        try:
            open_price = float(row['Open'])
            close_price = float(row['Close'])
            high_price = float(row['High']) if 'High' in row.index else close_price
            low_price = float(row['Low']) if 'Low' in row.index else close_price
        except (KeyError, TypeError):
            continue

        prev_close = None
        if 'Prev Close' in row.index:
            prev_close = float(row['Prev Close'])
        if prev_close is None and i > 0:
            prev_row = nifty.iloc[i - 1]
            prev_close = float(prev_row['Close'])
        if prev_close is None:
            continue

        # LLM filter: skip days rated AVOID (and CAUTION if strict)
        if llm_filter:
            try:
                from llm_market_analyzer import get_llm_rating
                rating = get_llm_rating(dt, thinking=False)
                skip = rating == "AVOID" or (llm_filter == "strict" and rating == "CAUTION")
                if skip:
                    llm_skipped += 1
                    if verbose:
                        print(f"  {dt}: SKIPPED (LLM: {rating})")
                    continue
            except Exception as e:
                if verbose:
                    print(f"  {dt}: LLM error ({e}), proceeding")

        # Entry at open (~9:20)
        entry_price = open_price
        gap = entry_price - prev_close
        spread_type, gap_val = determine_spread_type(entry_price, prev_close)

        atm_strike = get_atm_strike(entry_price)
        if spread_type == 'PUT':
            otm_strike = atm_strike - HEDGE_DISTANCE
            right = 'PE'
        else:
            otm_strike = atm_strike + HEDGE_DISTANCE
            right = 'CE'

        expiry = get_nearest_expiry(dt)

        # Fetch options from nsefin
        if dt not in opts_cache:
            opts_cache[dt] = fetch_options_for_date(dt)
        opts = opts_cache[dt]
        if opts is None:
            continue

        # Match expiry - FNO uses datetime, we need to match
        expiry_str = expiry.strftime('%Y-%m-%d')
        opts_exp = opts.copy()
        opts_exp['expiry_dt'] = opts_exp['expiry'].apply(
            lambda x: x.strftime('%Y-%m-%d') if hasattr(x, 'strftime') else str(x)[:10]
        )
        expiries_avail = opts_exp['expiry_dt'].unique()
        # Use nearest expiry that exists
        if expiry_str not in expiries_avail and len(expiries_avail) > 0:
            expiry_str = sorted(expiries_avail)[0]

        atm_open, atm_close = get_option_prices(opts, atm_strike, right, expiry_str[:10])
        otm_open, otm_close = get_option_prices(opts, otm_strike, right, expiry_str[:10])

        if atm_open is None or otm_open is None or atm_open <= 0:
            continue

        entry_credit = atm_open - otm_open
        if entry_credit <= 0:
            continue

        exit_spread = (atm_close or atm_open) - (otm_close or otm_open)
        pnl = (entry_credit - exit_spread) * QUANTITY
        max_loss = (HEDGE_DISTANCE - entry_credit) * QUANTITY
        stop_threshold = max_loss * (STOP_LOSS_PERCENT / 100)

        # Approximate stop-loss
        exit_reason = "TIME"
        if spread_type == 'PUT' and (entry_price - low_price) > 100 and pnl < -stop_threshold:
            exit_reason = "STOP_LOSS"
            pnl = -stop_threshold
        elif spread_type == 'CALL' and (high_price - entry_price) > 100 and pnl < -stop_threshold:
            exit_reason = "STOP_LOSS"
            pnl = -stop_threshold

        results.append({
            'date': str(dt),
            'spread_type': spread_type,
            'gap': round(gap_val, 1),
            'atm': atm_strike,
            'otm': otm_strike,
            'entry_credit': round(entry_credit, 2),
            'pnl': round(pnl, 0),
            'exit_reason': exit_reason,
        })

        if verbose:
            print(f"  {dt}: {spread_type} | gap={gap_val:.0f} | credit={entry_credit:.0f} | P&L=₹{pnl:.0f}")
        elif len(results) % 20 == 0 and len(results) > 0:
            print(f"  Processed {len(results)} trades...")

    if not results:
        print("No valid trades generated. Check data availability.")
        return None

    # Summary
    df = __import__('pandas').DataFrame(results)
    total_pnl = df['pnl'].sum()
    wins = (df['pnl'] > 0).sum()
    losses = (df['pnl'] <= 0).sum()
    win_rate = (wins / len(df) * 100) if df.shape[0] > 0 else 0

    print("\n" + "=" * 60)
    print("BACKTEST RESULTS")
    print("=" * 60)
    print(f"Total trades:     {len(df)}")
    print(f"Winning trades:  {wins} ({win_rate:.1f}%)")
    print(f"Losing trades:   {losses}")
    print(f"Total P&L:      ₹{total_pnl:,.0f}")
    print(f"Avg P&L/trade:  ₹{df['pnl'].mean():,.0f}")
    print(f"Max single win: ₹{df['pnl'].max():,.0f}")
    print(f"Max single loss: ₹{df['pnl'].min():,.0f}")
    print("=" * 60)

    df['cumulative_pnl'] = df['pnl'].cumsum()
    print(f"\nMax drawdown: ₹{abs(df['cumulative_pnl'].min()):,.0f}")
    print(f"Put spreads: {(df['spread_type']=='PUT').sum()} | Call spreads: {(df['spread_type']=='CALL').sum()}")
    if llm_filter and llm_skipped > 0:
        print(f"LLM skipped: {llm_skipped} days")

    return df


def main():
    parser = argparse.ArgumentParser(description='Backtest 9:20 Credit Spread Strategy')
    parser.add_argument('--start', type=str, help='Start date (YYYY-MM-DD)')
    parser.add_argument('--end', type=str, help='End date (YYYY-MM-DD)')
    parser.add_argument('--years', type=float, default=1, help='Years to backtest (default: 1)')
    parser.add_argument('-o', '--output', type=str, help='Export results to CSV')
    parser.add_argument('-v', '--verbose', action='store_true', help='Show each trade')
    parser.add_argument('--llm-filter', nargs='?', const='avoid', default=None, choices=['avoid', 'strict'],
                        metavar='MODE',
                        help='Skip days: avoid=AVOID only, strict=AVOID+CAUTION. Requires NVIDIA_API_KEY, NEWS_API_KEY')
    args = parser.parse_args()

    end_date = date.today()
    if args.end:
        end_date = date.fromisoformat(args.end)

    if args.start:
        start_date = date.fromisoformat(args.start)
    else:
        start_date = end_date - timedelta(days=int(args.years * 365))

    df = run_backtest(start_date, end_date, verbose=args.verbose, llm_filter=args.llm_filter)
    if df is not None and args.output:
        df.to_csv(args.output, index=False)
        print(f"\nExported to {args.output}")


if __name__ == "__main__":
    main()

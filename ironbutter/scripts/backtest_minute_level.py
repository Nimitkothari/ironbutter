#!/usr/bin/env python3
"""
9:20 AM Credit Spread Strategy - MINUTE-LEVEL BACKTEST
=======================================================
More realistic backtest using minute-level data when available.

Approach:
1. For recent data (last 60 days): Use yfinance minute-level NIFTY data
2. For older data: Use daily OHLC with simulated minute-by-minute monitoring
3. Simulates minute-by-minute P&L checks and immediate exits when targets are hit

This addresses the limitation where daily backtests assume exit at close price,
while live trading exits immediately when targets are hit.
"""

import argparse
import logging
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))

logging.getLogger("yfinance").setLevel(logging.CRITICAL)

# Configuration
QUANTITY = 65
GAP_THRESHOLD = 50
HEDGE_DISTANCE = 150
STOP_LOSS_PERCENT = 35
STRIKE_STEP = 50
MAX_GAP = 200

# Enhanced Filters
MIN_CREDIT_THRESHOLD = 45
MIN_CREDIT_TO_RISK_RATIO = 0.28
EARLY_PROFIT_PERCENT = 60

# Trading Charges (Zerodha)
BROKERAGE_PER_ORDER = 20
STT_RATE = 0.001
TRANSACTION_CHARGE_RATE = 0.0003503
SEBI_CHARGE_RATE = 0.0000001
STAMP_DUTY_RATE = 0.00003
GST_RATE = 0.18
INCLUDE_CHARGES = True


def calculate_trading_charges(entry_credit, exit_spread, quantity):
    """
    Calculate all trading charges for a credit spread trade.
    
    Charges breakdown:
    - Brokerage: ₹20 per order (4 orders = ₹80)
    - STT: 0.1% on entry premium (selling options)
    - Transaction: 0.03503% on total premium
    - SEBI: ₹10 per crore = 0.00001% on total premium
    - Stamp Duty: 0.003% on buy side premium
    - GST: 18% on (brokerage + SEBI + transaction)
    """
    if not INCLUDE_CHARGES:
        return 0
    
    total_orders = 4
    total_brokerage = total_orders * BROKERAGE_PER_ORDER
    
    entry_premium = entry_credit * quantity
    exit_premium = abs(exit_spread) * quantity
    total_premium = entry_premium + exit_premium
    
    # STT: 0.1% on entry premium (selling options)
    stt = entry_premium * STT_RATE
    
    # Transaction charges: 0.03503% on total premium
    transaction_charge = total_premium * TRANSACTION_CHARGE_RATE
    
    # SEBI: ₹10 per crore = (premium / 1 crore) * 10
    sebi_charge = (total_premium / 10000000) * 10
    
    # Stamp Duty: 0.003% on buy side premium (entry buy OTM + exit buy ATM)
    # For credit spread: entry buy = OTM premium, exit buy = ATM premium
    # Simplified: use average of entry/exit premium for buy side
    buy_side_premium = (entry_premium + exit_premium) * 0.5
    stamp_duty = buy_side_premium * STAMP_DUTY_RATE
    
    # GST: 18% on (brokerage + SEBI + transaction charges)
    gst_base = total_brokerage + sebi_charge + transaction_charge
    gst = gst_base * GST_RATE
    
    total_charges = total_brokerage + stt + transaction_charge + sebi_charge + stamp_duty + gst
    return total_charges


def get_atm_strike(spot_price):
    """Round spot price to nearest strike price."""
    return round(spot_price / STRIKE_STEP) * STRIKE_STEP


def determine_spread_type(current_price, previous_close):
    """Determine spread type based on gap."""
    gap = current_price - previous_close
    if gap > GAP_THRESHOLD:
        return 'PUT', gap
    elif gap < -GAP_THRESHOLD:
        return 'CALL', gap
    else:
        return 'PUT', gap


def get_nearest_expiry(trade_date):
    """Get nearest Thursday expiry (NIFTY options expire on Thursdays)."""
    days_ahead = 3 - trade_date.weekday()
    if days_ahead <= 0:
        days_ahead += 7
    return trade_date + timedelta(days=days_ahead)


def fetch_options_for_date(dt):
    """Fetch NIFTY options from nsefin FNO bhavcopy."""
    try:
        import nsefin
        nse = nsefin.NSEClient()
        fo = nse.get_fno_bhav_copy(datetime.combine(dt, datetime.min.time()))
        if fo is None or fo.empty:
            return None
        opts = fo[(fo['symbol'] == 'NIFTY') & (fo['category'] == 'IDO')]
        return opts
    except Exception:
        return None


def get_option_prices(opts, strike, right, expiry_str):
    """Get open and close prices for an option."""
    try:
        # nsefin uses 'right' column, not 'option_type'
        opt = opts[
            (opts['strike'] == strike) &
            (opts['right'] == right) &
            (opts['expiry'].astype(str).str.startswith(expiry_str[:10]))
        ]
        if opt.empty:
            return None, None
        opt_row = opt.iloc[0]
        open_price = float(opt_row.get('open', opt_row.get('open_price', 0)))
        close_price = float(opt_row.get('close', opt_row.get('close_price', 0)))
        return open_price, close_price
    except Exception as e:
        return None, None


def estimate_option_price_from_index(spot_price, strike, right, entry_credit, time_to_expiry_days, iv=0.15):
    """
    Estimate option price using simplified Black-Scholes approximation.
    This is used when we have minute-level index data but not option data.
    
    Args:
        spot_price: Current NIFTY index price
        strike: Option strike price
        right: 'CE' or 'PE'
        entry_credit: Original credit received (for calibration)
        time_to_expiry_days: Days to expiry
        iv: Implied volatility (default 15%)
    
    Returns:
        Estimated option price
    """
    # Simplified approximation: intrinsic value + time value
    if right == 'CE':
        intrinsic = max(0, spot_price - strike)
    else:
        intrinsic = max(0, strike - spot_price)
    
    # Time value decay (simplified)
    time_value = entry_credit * (time_to_expiry_days / 7.0)  # Rough approximation
    time_value = max(0, time_value)
    
    return intrinsic + time_value * 0.5  # Conservative estimate


def fetch_nifty_minute_data(start_date, end_date):
    """
    Fetch minute-level NIFTY data from yfinance.
    
    IMPORTANT LIMITATIONS:
    - yfinance allows only 7-8 days of 1-minute data per request
    - Data must be within the last 60 days
    - We fetch in chunks of 7 days and combine them
    """
    try:
        import yfinance as yf
        
        # Calculate days difference
        days_diff = (end_date - start_date).days
        
        # yfinance limit: max 7-8 days per request, and only within last 60 days
        max_days_available = 60
        max_days_per_request = 7
        
        if days_diff > max_days_available:
            # Can only get minute data for last 60 days
            recent_start = end_date - timedelta(days=max_days_available)
            print(f"  Note: Minute data only available for last {max_days_available} days")
            print(f"  Fetching minute data from {recent_start} to {end_date}")
            start_date = recent_start
        
        # Fetch in chunks of 7 days
        all_data = []
        current_start = start_date
        
        while current_start < end_date:
            current_end = min(current_start + timedelta(days=max_days_per_request), end_date)
            
            try:
                chunk = yf.download('^NSEI', start=current_start, end=current_end,
                                  interval='1m', progress=False, auto_adjust=True)
                
                if chunk is not None and not chunk.empty:
                    all_data.append(chunk)
                    print(f"    Fetched {current_start} to {current_end}: {len(chunk)} candles")
                
            except Exception as e:
                print(f"    Warning: Could not fetch {current_start} to {current_end}: {e}")
            
            current_start = current_end
        
        if not all_data:
            return None
        
        # Combine all chunks
        data = pd.concat(all_data)
        data = data[~data.index.duplicated(keep='first')]  # Remove duplicates
        data = data.sort_index()
        
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)
        
        # Filter to market hours (9:15 AM to 3:30 PM IST)
        # Note: yfinance returns UTC times, so we need to convert
        # For simplicity, we'll filter by time component
        try:
            data = data.between_time('09:15', '15:30')
        except Exception:
            # If timezone issues, try without filtering
            pass
        
        print(f"  Total minute candles fetched: {len(data)}")
        return data
    except Exception as e:
        print(f"  Error fetching minute data: {e}")
        return None


def fetch_nifty_daily_data(start_date, end_date):
    """Fetch daily OHLC NIFTY data from yfinance."""
    try:
        import yfinance as yf
        data = yf.download('^NSEI', start=start_date, end=end_date,
                         progress=False, auto_adjust=True)
        if data is None or data.empty:
            return None
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)
        return data
    except Exception:
        return None


def simulate_minute_monitoring_daily_data(row, entry_credit, spread_type, atm_strike, otm_strike,
                                         entry_price, max_profit, early_profit_target, stop_threshold,
                                         expiry_date, trade_date):
    """
    Simulate minute-by-minute monitoring using daily OHLC data.
    
    This function checks if early profit or stop loss would have been hit during the day,
    and estimates exit time and price.
    """
    open_price = row['Open']
    high_price = row['High']
    low_price = row['Low']
    close_price = row['Close']
    
    # Estimate option prices at different index levels
    # Simplified: assume option price moves proportionally with index movement
    # This is a rough approximation
    
    # Calculate P&L at different points
    # For PUT spread: profits when index goes up (spread narrows)
    # For CALL spread: profits when index goes down (spread narrows)
    
    if spread_type == 'PUT':
        # PUT spread: profits when index rises
        # Check if early profit hit during the day
        # If high is significantly above entry, we likely hit early profit
        index_move_up = high_price - entry_price
        index_move_down = entry_price - low_price
        
        # Rough estimate: if index moved favorably by 50+ points, likely hit early profit
        if index_move_up > 50:
            # Estimate we hit early profit around mid-day
            exit_spread_estimate = entry_credit * (1 - EARLY_PROFIT_PERCENT / 100)
            return exit_spread_estimate, "EARLY_PROFIT", close_price
        
        # Check stop loss
        if index_move_down > 100:  # Significant adverse move
            # Estimate stop loss hit
            return entry_credit + (stop_threshold / QUANTITY), "STOP_LOSS", low_price
    else:  # CALL spread
        index_move_down = entry_price - low_price
        index_move_up = high_price - entry_price
        
        if index_move_down > 50:
            exit_spread_estimate = entry_credit * (1 - EARLY_PROFIT_PERCENT / 100)
            return exit_spread_estimate, "EARLY_PROFIT", close_price
        
        if index_move_up > 100:
            return entry_credit + (stop_threshold / QUANTITY), "STOP_LOSS", high_price
    
    # No early exit, use close price
    return None, "TIME", close_price


def simulate_minute_monitoring_minute_data(minute_data, entry_credit, spread_type, atm_strike, otm_strike,
                                          entry_price, max_profit, early_profit_target, stop_threshold,
                                          expiry_date, trade_date):
    """
    Simulate minute-by-minute monitoring using actual minute-level data.
    
    This is more accurate as it checks each minute to see when targets are hit.
    """
    trade_date_only = trade_date.date() if isinstance(trade_date, datetime) else trade_date
    
    # Filter data for this specific date (avoid modifying original dataframe)
    day_mask = minute_data.index.date == trade_date_only
    day_data = minute_data[day_mask].copy()
    
    if day_data.empty:
        return None, "TIME", None
    
    # Sort by time
    day_data = day_data.sort_index()
    
    # Estimate option prices at each minute using delta approximation
    # For credit spreads:
    # - ATM option delta: ~0.5 (more sensitive to index moves)
    # - OTM option delta: ~0.2-0.3 (less sensitive)
    # - Spread delta: ~0.2-0.3 (difference between ATM and OTM deltas)
    # However, for more accurate simulation, we use a higher delta factor
    # since options can move more than linear delta suggests (gamma effect)
    entry_spread = entry_credit
    
    # Track max profit and max loss during the day
    max_profit_seen = 0
    max_loss_seen = 0
    
    for idx, row in day_data.iterrows():
        current_index = row['Close']  # Use close of each minute candle
        
        if spread_type == 'PUT':
            # PUT spread: Sell ATM PE, Buy OTM PE
            # Profits when index rises (both options lose value, but ATM loses more)
            # Spread narrows when index rises
            index_move = current_index - entry_price
            # Use higher delta (0.3-0.4) to account for gamma and time decay effects
            spread_move = index_move * 0.35
            current_spread = max(0, entry_spread - spread_move)  # Spread can't go negative
        else:  # CALL spread
            # CALL spread: Sell ATM CE, Buy OTM CE
            # Profits when index falls (both options lose value, but ATM loses more)
            # Spread narrows when index falls
            index_move = entry_price - current_index
            spread_move = index_move * 0.35
            current_spread = max(0, entry_spread - spread_move)
        
        # Calculate P&L: (Entry credit - Current spread) * Quantity
        # If spread narrows (current < entry), we profit
        pnl = (entry_credit - current_spread) * QUANTITY
        
        # Track max profit/loss
        if pnl > max_profit_seen:
            max_profit_seen = pnl
        if pnl < max_loss_seen:
            max_loss_seen = pnl
        
        # Check early profit (positive P&L >= target)
        if pnl >= early_profit_target:
            return current_spread, "EARLY_PROFIT", current_index
        
        # Check stop loss (negative P&L <= -stop_threshold)
        if pnl <= -stop_threshold:
            return current_spread, "STOP_LOSS", current_index
    
    # No early exit, use last price of the day
    last_row = day_data.iloc[-1]
    last_index = last_row['Close']
    
    if spread_type == 'PUT':
        index_move = last_index - entry_price
        spread_move = index_move * 0.35
        exit_spread = max(0, entry_spread - spread_move)
    else:
        index_move = entry_price - last_index
        spread_move = index_move * 0.35
        exit_spread = max(0, entry_spread - spread_move)
    
    return exit_spread, "TIME", last_index


def run_backtest(start_date, end_date, use_minute_data=True, verbose=False):
    """Run backtest with minute-level simulation."""
    print("=" * 60)
    print("MINUTE-LEVEL BACKTEST - Enhanced Credit Spread Strategy")
    print("=" * 60)
    print(f"Period: {start_date} to {end_date}")
    print(f"Use minute data: {use_minute_data}")
    print("=" * 60)
    
    # Fetch data
    minute_data = None
    daily_data = None
    
    if use_minute_data:
        print("\nFetching minute-level NIFTY data (yfinance)...")
        minute_data = fetch_nifty_minute_data(start_date, end_date)
        if minute_data is not None:
            print(f"  Fetched {len(minute_data)} minute candles")
        else:
            print("  Could not fetch minute data, falling back to daily")
            use_minute_data = False
    
    # Always fetch daily data as fallback for previous close lookups
    print("\nFetching daily NIFTY data (yfinance)...")
    daily_data = fetch_nifty_daily_data(start_date, end_date)
    if daily_data is not None and not daily_data.empty:
        print(f"  Fetched {len(daily_data)} days")
    else:
        if not use_minute_data or minute_data is None:
            print("ERROR: Could not fetch NIFTY data.")
            return None
        print("  Warning: Could not fetch daily data (minute data will be used)")
    
    results = []
    gap_filtered = 0
    credit_filtered = 0
    ratio_filtered = 0
    early_profit_exits = 0
    stop_loss_exits = 0
    
    # Get trading dates
    if use_minute_data and minute_data is not None:
        trading_dates = sorted(set(minute_data.index.date))
        available_minute_dates = sorted(set(minute_data.index.date))
    else:
        trading_dates = daily_data.index.tolist()
        available_minute_dates = []
    
    opts_cache = {}
    
    for trade_date in trading_dates:
        if isinstance(trade_date, (pd.Timestamp, datetime)):
            dt = trade_date.date() if hasattr(trade_date, 'date') else trade_date
        else:
            dt = trade_date
        
        if dt.weekday() >= 5:
            continue
        
        # Get entry price and gap
        if use_minute_data and minute_data is not None:
            day_minutes = minute_data[minute_data.index.date == dt]
            if day_minutes.empty:
                continue
            entry_row = day_minutes.iloc[0]  # First minute (9:15 AM)
            entry_price = entry_row['Open']
            
            # Get previous close - search backwards through available dates
            # This handles weekends, holidays, and missing data days
            prev_close = None
            for avail_date in reversed(available_minute_dates):
                if avail_date < dt:
                    prev_day_data = minute_data[minute_data.index.date == avail_date]
                    if not prev_day_data.empty:
                        prev_close = prev_day_data.iloc[-1]['Close']
                        break
            
            # Fallback: try daily data
            if prev_close is None and daily_data is not None:
                for prev_idx in range(len(daily_data.index) - 1, -1, -1):
                    prev_dt = daily_data.index[prev_idx]
                    prev_dt_date = prev_dt.date() if hasattr(prev_dt, 'date') else prev_dt
                    if prev_dt_date < dt:
                        prev_close = daily_data.iloc[prev_idx]['Close']
                        break
            
            if prev_close is None:
                if verbose:
                    print(f"  {dt}: SKIPPED (No previous close data)")
                continue
        else:
            if dt not in daily_data.index:
                continue
            row = daily_data.loc[dt]
            entry_price = row['Open']
            prev_idx = daily_data.index.get_loc(dt)
            if prev_idx == 0:
                continue
            prev_row = daily_data.iloc[prev_idx - 1]
            prev_close = prev_row['Close']
        
        gap = entry_price - prev_close
        
        # Gap filter
        if abs(gap) > MAX_GAP:
            gap_filtered += 1
            if verbose:
                print(f"  {dt}: SKIPPED (Extreme gap: {gap:.1f} pts)")
            continue
        
        spread_type, gap_val = determine_spread_type(entry_price, prev_close)
        atm_strike = get_atm_strike(entry_price)
        
        if spread_type == 'PUT':
            otm_strike = atm_strike - HEDGE_DISTANCE
            right = 'PE'
        else:
            otm_strike = atm_strike + HEDGE_DISTANCE
            right = 'CE'
        
        # Get option prices
        if dt not in opts_cache:
            opts_cache[dt] = fetch_options_for_date(dt)
        opts = opts_cache[dt]
        if opts is None:
            continue
        
        # Get available expiries from data and use the nearest one
        available_expiries = sorted(opts['expiry'].unique())
        if not available_expiries:
            continue
        
        # Find nearest expiry that's >= trade date
        expiry = None
        for exp_str in available_expiries:
            try:
                exp_date = pd.to_datetime(exp_str).date()
                if exp_date >= dt:
                    expiry = exp_date
                    break
            except:
                continue
        
        if expiry is None:
            expiry = pd.to_datetime(available_expiries[0]).date()
        
        expiry_str = str(expiry)
        atm_open, atm_close = get_option_prices(opts, atm_strike, right, expiry_str)
        otm_open, otm_close = get_option_prices(opts, otm_strike, right, expiry_str)
        
        if atm_open is None or otm_open is None or atm_open <= 0:
            continue
        
        entry_credit = atm_open - otm_open
        if entry_credit <= 0:
            continue
        
        # Filters
        if entry_credit < MIN_CREDIT_THRESHOLD:
            credit_filtered += 1
            if verbose:
                print(f"  {dt}: SKIPPED (Low credit: {entry_credit:.1f})")
            continue
        
        credit_to_risk_ratio = entry_credit / HEDGE_DISTANCE
        if credit_to_risk_ratio < MIN_CREDIT_TO_RISK_RATIO:
            ratio_filtered += 1
            if verbose:
                print(f"  {dt}: SKIPPED (Low ratio: {credit_to_risk_ratio:.2%})")
            continue
        
        # Calculate targets
        max_profit = entry_credit * QUANTITY
        early_profit_target = max_profit * (EARLY_PROFIT_PERCENT / 100)
        max_loss = (HEDGE_DISTANCE - entry_credit) * QUANTITY
        stop_threshold = max_loss * (STOP_LOSS_PERCENT / 100)
        
        # Simulate minute-by-minute monitoring
        if use_minute_data and minute_data is not None:
            exit_spread, exit_reason, exit_index = simulate_minute_monitoring_minute_data(
                minute_data, entry_credit, spread_type, atm_strike, otm_strike,
                entry_price, max_profit, early_profit_target, stop_threshold,
                expiry, dt
            )
        else:
            row = daily_data.loc[dt]
            exit_spread, exit_reason, exit_index = simulate_minute_monitoring_daily_data(
                row, entry_credit, spread_type, atm_strike, otm_strike,
                entry_price, max_profit, early_profit_target, stop_threshold,
                expiry, dt
            )
        
        # IMPORTANT: Use actual option close prices when available (more accurate than delta approximation)
        # The minute-by-minute simulation is used to determine WHEN to exit, but we use actual prices for P&L
        actual_exit_spread = (atm_close or atm_open) - (otm_close or otm_open)
        if actual_exit_spread is None or (atm_close is None and atm_open is None):
            continue  # Skip if we can't get exit prices
        
        # Calculate gross P&L using actual option prices
        gross_pnl = (entry_credit - actual_exit_spread) * QUANTITY
        
        # Apply early profit cap or stop loss based on exit reason from simulation
        if exit_reason == "EARLY_PROFIT":
            # If simulation says we hit early profit, cap at target
            # But use actual exit spread for charges calculation
            gross_pnl = min(gross_pnl, early_profit_target)  # Cap at target, but don't exceed actual P&L
            early_profit_exits += 1
        elif exit_reason == "STOP_LOSS":
            # If simulation says we hit stop loss, cap loss at threshold
            gross_pnl = max(gross_pnl, -stop_threshold)  # Cap loss at threshold
            stop_loss_exits += 1
        
        # Calculate trading charges using actual exit spread (not simulated)
        trading_charges = calculate_trading_charges(entry_credit, actual_exit_spread, QUANTITY)
        
        # Net P&L after charges
        pnl = gross_pnl - trading_charges
        
        results.append({
            'date': str(dt),
            'spread_type': spread_type,
            'gap': round(gap_val, 1),
            'atm': atm_strike,
            'otm': otm_strike,
            'entry_credit': round(entry_credit, 2),
            'gross_pnl': round(gross_pnl, 0),
            'trading_charges': round(trading_charges, 2),
            'pnl': round(pnl, 0),
            'exit_reason': exit_reason,
        })
        
        if verbose:
            print(f"  {dt}: {spread_type} | gap={gap_val:.0f} | credit={entry_credit:.0f} | "
                  f"P&L=₹{pnl:.0f} | {exit_reason}")
        elif len(results) % 20 == 0:
            print(f"  Processed {len(results)} trades...")
    
    if not results:
        print("No valid trades generated.")
        return None
    
    df = pd.DataFrame(results)
    total_pnl = df['pnl'].sum()
    total_gross_pnl = df['gross_pnl'].sum()
    total_charges = df['trading_charges'].sum()
    wins = (df['pnl'] > 0).sum()
    losses = (df['pnl'] <= 0).sum()
    win_rate = (wins / len(df) * 100) if len(df) > 0 else 0
    
    print("\n" + "=" * 60)
    print("BACKTEST RESULTS")
    print("=" * 60)
    print(f"Total trades:     {len(df)}")
    print(f"Winning trades:  {wins} ({win_rate:.1f}%)")
    print(f"Losing trades:   {losses}")
    print(f"\nGross P&L:       ₹{total_gross_pnl:,.0f}")
    print(f"Trading Charges: ₹{total_charges:,.0f}")
    print(f"Net P&L:         ₹{total_pnl:,.0f}")
    print(f"Net as % of Gross: {(total_pnl/total_gross_pnl*100):.1f}%" if total_gross_pnl > 0 else "N/A")
    print(f"\nAvg P&L/trade:  ₹{df['pnl'].mean():,.0f}")
    print(f"Max single win: ₹{df['pnl'].max():,.0f}")
    print(f"Max single loss: ₹{df['pnl'].min():,.0f}")
    print(f"\nEarly profit exits: {early_profit_exits}")
    print(f"Stop loss exits: {stop_loss_exits}")
    print(f"Time exits: {(df['exit_reason']=='TIME').sum()}")
    print(f"\nTrades skipped:")
    print(f"  Extreme gaps: {gap_filtered}")
    print(f"  Low credit: {credit_filtered}")
    print(f"  Low ratio: {ratio_filtered}")
    print("=" * 60)
    
    return df


def main():
    parser = argparse.ArgumentParser(description='Minute-Level Backtest for Credit Spread Strategy')
    parser.add_argument('--start', type=str, help='Start date (YYYY-MM-DD)')
    parser.add_argument('--end', type=str, help='End date (YYYY-MM-DD)')
    parser.add_argument('--days', type=int, default=60, help='Days to backtest (default: 60, max for minute data)')
    parser.add_argument('--no-minute', action='store_true', help='Use daily data only (no minute simulation)')
    parser.add_argument('-o', '--output', type=str, help='Export results to CSV')
    parser.add_argument('-v', '--verbose', action='store_true', help='Show each trade')
    args = parser.parse_args()
    
    end_date = date.today()
    if args.end:
        end_date = date.fromisoformat(args.end)
    
    if args.start:
        start_date = date.fromisoformat(args.start)
    else:
        start_date = end_date - timedelta(days=args.days)
    
    use_minute = not args.no_minute
    
    df = run_backtest(start_date, end_date, use_minute_data=use_minute, verbose=args.verbose)
    if df is not None and args.output:
        df.to_csv(args.output, index=False)
        print(f"\nExported to {args.output}")


if __name__ == "__main__":
    main()

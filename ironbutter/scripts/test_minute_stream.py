#!/usr/bin/env python3
"""
Test minute-by-minute streaming for a specific date (Feb 6, 2026)
Shows how the strategy monitors and exits trades in real-time
"""

import sys
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

# Setup logging (optional, can be used when called standalone)
LOG_DIR = Path(__file__).parent.parent / 'logs'
LOG_DIR.mkdir(exist_ok=True)

from backtest_minute_level import (
    fetch_nifty_minute_data, fetch_options_for_date, get_option_prices,
    get_atm_strike, determine_spread_type, get_nearest_expiry,
    calculate_trading_charges, QUANTITY, HEDGE_DISTANCE, MIN_CREDIT_THRESHOLD,
    MIN_CREDIT_TO_RISK_RATIO, EARLY_PROFIT_PERCENT, STOP_LOSS_PERCENT
)

def stream_minute_by_minute(test_date, minute_data=None):
    """Stream minute-by-minute P&L for a given trade date.
    
    Args:
        test_date: The date to test
        minute_data: Pre-fetched minute data (optional, avoids redundant API calls)
    """
    print("=" * 80)
    print(f"MINUTE-BY-MINUTE STREAM TEST - {test_date}")
    print("=" * 80)
    
    # Fetch minute data if not provided
    if minute_data is None:
        end = date.today()
        start = end - timedelta(days=60)
        minute_data = fetch_nifty_minute_data(start, end)
    
    if minute_data is None:
        print("ERROR: Could not fetch minute data")
        return
    
    # Get data for test date
    day_mask = minute_data.index.date == test_date
    day_data = minute_data[day_mask].copy()
    
    if day_data.empty:
        print(f"ERROR: No minute data for {test_date}")
        return
    
    day_data = day_data.sort_index()
    
    # Get entry price (first minute of the day)
    entry_row = day_data.iloc[0]
    entry_price = entry_row['Open']
    entry_time = day_data.index[0]
    
    print(f"\n📊 ENTRY SETUP")
    print(f"Entry Time: {entry_time}")
    print(f"Entry Price: {entry_price:.2f}")
    
    # Get previous close - search backwards through available data dates
    # This handles weekends, holidays, and missing data days
    available_dates = sorted(set(minute_data.index.date))
    prev_close = None
    
    for avail_date in reversed(available_dates):
        if avail_date < test_date:
            prev_day_data = minute_data[minute_data.index.date == avail_date]
            if not prev_day_data.empty:
                prev_close = prev_day_data.iloc[-1]['Close']
                print(f"Previous close from: {avail_date}")
                break
    
    # Fallback: try daily data from yfinance
    if prev_close is None:
        try:
            import yfinance as yf
            daily = yf.download('^NSEI', start=test_date - timedelta(days=10), end=test_date,
                              progress=False, auto_adjust=True)
            if daily is not None and not daily.empty:
                if isinstance(daily.columns, pd.MultiIndex):
                    daily.columns = daily.columns.get_level_values(0)
                prev_close = daily.iloc[-1]['Close']
                print(f"Previous close from daily data: {daily.index[-1].date()}")
        except Exception as e:
            print(f"Warning: Could not fetch daily fallback: {e}")
    
    if prev_close is None:
        print("ERROR: No previous day data (checked all available dates + daily fallback)")
        return
    gap = entry_price - prev_close
    
    print(f"Previous Close: {prev_close:.2f}")
    print(f"Gap: {gap:.2f} points")
    
    # Determine spread type
    spread_type, gap_val = determine_spread_type(entry_price, prev_close)
    atm_strike = get_atm_strike(entry_price)
    
    if spread_type == 'PUT':
        otm_strike = atm_strike - HEDGE_DISTANCE
        right = 'PE'
    else:
        otm_strike = atm_strike + HEDGE_DISTANCE
        right = 'CE'
    
    print(f"\n📈 TRADE SETUP")
    print(f"Spread Type: {spread_type} Credit Spread")
    print(f"ATM Strike: {atm_strike}")
    print(f"OTM Strike: {otm_strike}")
    print(f"Option Type: {right}")
    
    # Get option prices
    expiry = get_nearest_expiry(test_date)
    opts = fetch_options_for_date(test_date)
    
    if opts is None:
        print("ERROR: No option data")
        return
    
    # Find available expiry
    available_expiries = sorted(opts['expiry'].unique())
    expiry_date = None
    for exp_str in available_expiries:
        try:
            exp_date = pd.to_datetime(exp_str).date()
            if exp_date >= test_date:
                expiry_date = exp_date
                break
        except:
            continue
    
    if expiry_date is None:
        expiry_date = pd.to_datetime(available_expiries[0]).date()
    
    expiry_str = str(expiry_date)
    atm_open, atm_close = get_option_prices(opts, atm_strike, right, expiry_str)
    otm_open, otm_close = get_option_prices(opts, otm_strike, right, expiry_str)
    
    if atm_open is None or otm_open is None:
        print("ERROR: Could not get option prices")
        return
    
    entry_credit = atm_open - otm_open
    print(f"\n💰 OPTION PRICES")
    print(f"ATM {right} Open: ₹{atm_open:.2f}")
    print(f"OTM {right} Open: ₹{otm_open:.2f}")
    print(f"Entry Credit: ₹{entry_credit:.2f} per unit")
    print(f"Total Credit: ₹{entry_credit * QUANTITY:.2f}")
    
    # Check filters
    if entry_credit < MIN_CREDIT_THRESHOLD:
        print(f"\n❌ FILTER FAILED: Low credit ({entry_credit:.1f} < {MIN_CREDIT_THRESHOLD})")
        return
    
    credit_to_risk_ratio = entry_credit / HEDGE_DISTANCE
    if credit_to_risk_ratio < MIN_CREDIT_TO_RISK_RATIO:
        print(f"\n❌ FILTER FAILED: Low ratio ({credit_to_risk_ratio:.2%} < {MIN_CREDIT_TO_RISK_RATIO:.0%})")
        return
    
    print(f"✅ All filters passed (Credit/Risk: {credit_to_risk_ratio:.2%})")
    
    # Calculate targets
    max_profit = entry_credit * QUANTITY
    early_profit_target = max_profit * (EARLY_PROFIT_PERCENT / 100)
    max_loss = (HEDGE_DISTANCE - entry_credit) * QUANTITY
    stop_threshold = max_loss * (STOP_LOSS_PERCENT / 100)
    
    print(f"\n🎯 TARGETS")
    print(f"Max Profit: ₹{max_profit:.2f}")
    print(f"Early Profit Target: ₹{early_profit_target:.2f} ({EARLY_PROFIT_PERCENT}% of max)")
    print(f"Max Loss: ₹{max_loss:.2f}")
    print(f"Stop Loss Threshold: ₹{stop_threshold:.2f} ({STOP_LOSS_PERCENT}% of max)")
    
    # Stream minute-by-minute
    print(f"\n{'='*80}")
    print("MINUTE-BY-MINUTE STREAM")
    print(f"{'='*80}")
    print(f"{'Time':<12} {'Index':<10} {'Move':<10} {'Spread':<10} {'P&L':<12} {'Status':<20}")
    print("-" * 80)
    
    entry_spread = entry_credit
    exit_triggered = False
    exit_reason = None
    exit_time = None
    final_pnl = None
    
    for idx, row in day_data.iterrows():
        current_time = idx.strftime('%H:%M:%S')
        current_index = row['Close']
        
        # Calculate spread movement
        if spread_type == 'PUT':
            index_move = current_index - entry_price
            spread_move = index_move * 0.35
            current_spread = max(0, entry_spread - spread_move)
        else:  # CALL
            index_move = entry_price - current_index
            spread_move = index_move * 0.35
            current_spread = max(0, entry_spread - spread_move)
        
        # Calculate P&L
        pnl = (entry_credit - current_spread) * QUANTITY
        
        # Check exit conditions
        status = "MONITORING"
        if not exit_triggered:
            if pnl >= early_profit_target:
                status = f"✅ EARLY PROFIT HIT!"
                exit_triggered = True
                exit_reason = "EARLY_PROFIT"
                exit_time = current_time
                final_pnl = early_profit_target
            elif pnl <= -stop_threshold:
                status = f"🛑 STOP LOSS HIT!"
                exit_triggered = True
                exit_reason = "STOP_LOSS"
                exit_time = current_time
                final_pnl = -stop_threshold
        
        # Print every minute (or every 5 minutes if too many)
        if len(day_data) > 100:
            # Print every 5 minutes
            minute_num = (idx - day_data.index[0]).total_seconds() / 60
            if minute_num % 5 == 0 or exit_triggered or abs(pnl) > early_profit_target * 0.8:
                # Highlight if close to targets
                if pnl >= early_profit_target * 0.9:
                    status = f"🔥 {status} (Near target!)"
                elif pnl <= -stop_threshold * 0.9:
                    status = f"⚠️  {status} (Near stop!)"
                print(f"{current_time:<12} {current_index:<10.2f} {index_move:<10.2f} "
                      f"{current_spread:<10.2f} ₹{pnl:<11.0f} {status:<20}")
        else:
            # Print every minute, highlight important moments
            if pnl >= early_profit_target * 0.9 or pnl <= -stop_threshold * 0.9:
                if pnl >= early_profit_target * 0.9:
                    status = f"🔥 {status} (Near target!)"
                else:
                    status = f"⚠️  {status} (Near stop!)"
            print(f"{current_time:<12} {current_index:<10.2f} {index_move:<10.2f} "
                  f"{current_spread:<10.2f} ₹{pnl:<11.0f} {status:<20}")
        
        if exit_triggered:
            break
    
    # Final summary
    if not exit_triggered:
        # Use actual option close prices
        actual_exit_spread = (atm_close or atm_open) - (otm_close or otm_open)
        final_pnl = (entry_credit - actual_exit_spread) * QUANTITY
        exit_reason = "TIME"
        exit_time = day_data.index[-1].strftime('%H:%M:%S')
    
    print("-" * 80)
    print(f"\n📊 FINAL RESULTS")
    print(f"Exit Time: {exit_time}")
    print(f"Exit Reason: {exit_reason}")
    print(f"Gross P&L: ₹{final_pnl:.2f}")
    
    # Calculate charges
    actual_exit_spread = (atm_close or atm_open) - (otm_close or otm_open)
    trading_charges = calculate_trading_charges(entry_credit, actual_exit_spread, QUANTITY)
    net_pnl = final_pnl - trading_charges
    
    print(f"Trading Charges: ₹{trading_charges:.2f}")
    print(f"Net P&L: ₹{net_pnl:.2f}")
    print(f"Net as % of Gross: {(net_pnl/final_pnl*100):.1f}%" if final_pnl > 0 else "N/A")
    
    print(f"\n📈 OPTION PRICES (Close)")
    print(f"ATM {right} Close: ₹{atm_close or atm_open:.2f}")
    print(f"OTM {right} Close: ₹{otm_close or otm_open:.2f}")
    print(f"Exit Spread: ₹{actual_exit_spread:.2f}")


if __name__ == "__main__":
    # Test with Feb 6, 2026
    test_date = date(2026, 2, 6)
    stream_minute_by_minute(test_date)

#!/usr/bin/env python3
"""
Test minute-by-minute streaming for last 1 month (approximately 20-22 trading days)
Shows how the strategy performs over a longer period
Saves execution logs to files
"""

import sys
import logging
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_minute_stream import stream_minute_by_minute

# Setup logging directory
LOG_DIR = Path(__file__).parent.parent / 'logs'
LOG_DIR.mkdir(exist_ok=True)

# Setup logger
log_file = LOG_DIR / f"minute_test_month_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


def test_last_month():
    """Test streaming for last 1 month (approximately 20-22 trading days)."""
    logger.info("=" * 80)
    logger.info("STARTING MINUTE-BY-MINUTE TEST FOR LAST 1 MONTH")
    logger.info(f"Log file: {log_file}")
    logger.info("=" * 80)
    
    end_date = date.today()
    
    # First, fetch minute data to see what dates are available
    from backtest_minute_level import fetch_nifty_minute_data
    start_date = end_date - timedelta(days=60)  # yfinance limit
    minute_data = fetch_nifty_minute_data(start_date, end_date)
    
    if minute_data is None or minute_data.empty:
        logger.error("ERROR: Could not fetch minute data")
        print("ERROR: Could not fetch minute data")
        return
    
    # Get available trading dates from minute data
    available_dates = sorted(set(minute_data.index.date))
    logger.info(f"Found minute data for {len(available_dates)} trading days")
    
    # Get last month's trading days from available data
    # Limit to approximately 20-22 trading days
    trading_days = available_dates[-22:] if len(available_dates) >= 22 else available_dates
    
    logger.info(f"Testing {len(trading_days)} days with minute data available")
    
    logger.info("=" * 80)
    logger.info(f"TESTING LAST MONTH - {len(trading_days)} TRADING DAYS")
    logger.info(f"Date range: {trading_days[0]} to {trading_days[-1]}")
    logger.info("=" * 80)
    
    results = []
    
    for i, test_date in enumerate(trading_days, 1):
        logger.info(f"\n{'='*80}")
        logger.info(f"DAY {i}/{len(trading_days)}: {test_date}")
        logger.info(f"{'='*80}\n")
        
        # Show progress every 5 days
        if i % 5 == 0:
            print(f"\n⏳ Progress: {i}/{len(trading_days)} days processed...")
        
        try:
            # Capture output and parse results
            import io
            from contextlib import redirect_stdout
            
            f = io.StringIO()
            with redirect_stdout(f):
                stream_minute_by_minute(test_date, minute_data=minute_data)
            
            output = f.getvalue()
            # Log to file (but don't print all details to console to avoid clutter)
            logger.info(output)
            
            # Only print summary for each day to console
            lines = output.split('\n')
            for line in lines:
                if 'FINAL RESULTS' in line or 'Net P&L:' in line or 'Exit Reason:' in line:
                    print(line)
            
            # Extract key metrics
            trade_executed = False
            net_pnl = 0
            exit_reason = None
            
            for line in lines:
                if 'Entry Credit:' in line:
                    trade_executed = True
                if 'Exit Reason:' in line and trade_executed:
                    exit_reason = line.split(':')[-1].strip()
                if 'Net P&L:' in line and trade_executed:
                    try:
                        net_pnl_str = line.split('₹')[1].strip()
                        net_pnl = float(net_pnl_str.replace(',', ''))
                        results.append({
                            'date': test_date,
                            'net_pnl': net_pnl,
                            'executed': True,
                            'exit_reason': exit_reason
                        })
                    except:
                        pass
                    break
            
            if not trade_executed:
                # Check if trade was skipped
                skipped = False
                for line in lines:
                    if 'FILTER FAILED' in line or 'SKIPPED' in line or 'No minute data' in line or 'No previous day data' in line or 'ERROR' in line:
                        skipped = True
                        reason = line.split(':')[-1].strip() if ':' in line else 'Skipped'
                        results.append({
                            'date': test_date,
                            'net_pnl': 0,
                            'executed': False,
                            'reason': reason
                        })
                        print(f"  ⏸️  Skipped: {reason}")
                        break
                
                if not skipped:
                    results.append({
                        'date': test_date,
                        'net_pnl': 0,
                        'executed': False,
                        'reason': 'No trade data'
                    })
        
        except Exception as e:
            error_msg = f"ERROR testing {test_date}: {e}"
            logger.error(error_msg, exc_info=True)
            print(f"  ❌ Error: {str(e)[:50]}")
            results.append({
                'date': test_date,
                'net_pnl': 0,
                'executed': False,
                'reason': f'Error: {str(e)[:50]}'
            })
    
    # Summary
    summary = "\n" + "=" * 80 + "\nSUMMARY - LAST MONTH\n" + "=" * 80
    logger.info(summary)
    print(summary)
    
    executed_trades = [r for r in results if r.get('executed', False)]
    skipped_trades = [r for r in results if not r.get('executed', False)]
    
    stats_msg = f"\n📊 TRADE STATISTICS\nTotal days tested: {len(results)}\nTrades executed: {len(executed_trades)}\nTrades skipped: {len(skipped_trades)}"
    logger.info(stats_msg)
    print(stats_msg)
    
    if executed_trades:
        total_pnl = sum(r['net_pnl'] for r in executed_trades)
        wins = [r for r in executed_trades if r['net_pnl'] > 0]
        losses = [r for r in executed_trades if r['net_pnl'] <= 0]
        
        # Exit reason breakdown
        early_profit_exits = [r for r in executed_trades if r.get('exit_reason') == 'EARLY_PROFIT']
        stop_loss_exits = [r for r in executed_trades if r.get('exit_reason') == 'STOP_LOSS']
        time_exits = [r for r in executed_trades if r.get('exit_reason') == 'TIME']
        
        pnl_msg = f"\n💰 P&L SUMMARY\nTotal Net P&L: ₹{total_pnl:,.2f}\nWinning trades: {len(wins)} ({len(wins)/len(executed_trades)*100:.1f}%)\nLosing trades: {len(losses)}\nAverage P&L per trade: ₹{total_pnl/len(executed_trades):,.2f}"
        if wins:
            pnl_msg += f"\nBest trade: ₹{max(w['net_pnl'] for w in wins):,.2f}"
        if losses:
            pnl_msg += f"\nWorst trade: ₹{min(l['net_pnl'] for l in losses):,.2f}"
        
        exit_msg = f"\n🚪 EXIT REASONS\nEarly Profit: {len(early_profit_exits)}\nStop Loss: {len(stop_loss_exits)}\nTime Exit: {len(time_exits)}"
        
        logger.info(pnl_msg)
        logger.info(exit_msg)
        print(pnl_msg)
        print(exit_msg)
    
    if skipped_trades:
        skipped_msg = f"\n⏸️  SKIPPED TRADES ({len(skipped_trades)} days)"
        # Group by reason
        skip_reasons = {}
        for r in skipped_trades:
            reason = r.get('reason', 'Unknown')
            skip_reasons[reason] = skip_reasons.get(reason, 0) + 1
        
        for reason, count in skip_reasons.items():
            skipped_msg += f"\n  {reason}: {count}"
        
        logger.info(skipped_msg)
        print(skipped_msg)
    
    # Detailed results table
    detail_header = f"\n{'='*80}\nDETAILED RESULTS\n{'='*80}\n{'Date':<12} {'Status':<20} {'Exit Reason':<15} {'Net P&L':<15}\n{'-' * 80}"
    logger.info(detail_header)
    print(detail_header)
    
    for r in results:
        if r.get('executed'):
            status = "✅ EXECUTED"
            exit_reason = r.get('exit_reason', 'TIME')
            pnl_str = f"₹{r['net_pnl']:,.2f}"
        else:
            status = f"⏸️  {r.get('reason', 'SKIPPED')[:18]}"
            exit_reason = "-"
            pnl_str = "-"
        
        detail_line = f"{r['date']:<12} {status:<20} {exit_reason:<15} {pnl_str:<15}"
        logger.info(detail_line)
        print(detail_line)
    
    footer = "=" * 80 + f"\n\n✅ Test completed. Log saved to: {log_file}\n"
    logger.info(footer)
    print(footer)


if __name__ == "__main__":
    test_last_month()

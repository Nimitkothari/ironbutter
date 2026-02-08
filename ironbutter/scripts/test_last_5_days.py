#!/usr/bin/env python3
"""
Test minute-by-minute streaming for last 5 trading days
Shows how the strategy performs day by day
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
log_file = LOG_DIR / f"minute_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

def test_last_5_days():
    """Test streaming for last 5 trading days."""
    logger.info("=" * 80)
    logger.info("STARTING MINUTE-BY-MINUTE TEST FOR LAST 5 TRADING DAYS")
    logger.info(f"Log file: {log_file}")
    logger.info("=" * 80)
    
    end_date = date.today()
    
    # Fetch minute data once for all days
    from backtest_minute_level import fetch_nifty_minute_data
    start_date = end_date - timedelta(days=14)
    minute_data = fetch_nifty_minute_data(start_date, end_date)
    
    if minute_data is None or minute_data.empty:
        logger.error("ERROR: Could not fetch minute data")
        print("ERROR: Could not fetch minute data")
        return
    
    # Get available trading days from the data
    available_dates = sorted(set(minute_data.index.date))
    trading_days = available_dates[-5:] if len(available_dates) >= 5 else available_dates
    
    logger.info("=" * 80)
    logger.info(f"TESTING LAST 5 TRADING DAYS")
    logger.info(f"Dates: {trading_days[0]} to {trading_days[-1]}")
    logger.info("=" * 80)
    
    results = []
    
    for i, test_date in enumerate(trading_days, 1):
        logger.info(f"\n{'='*80}")
        logger.info(f"DAY {i}/5: {test_date}")
        logger.info(f"{'='*80}\n")
        
        try:
            # Capture output and parse results
            import io
            from contextlib import redirect_stdout
            
            f = io.StringIO()
            with redirect_stdout(f):
                stream_minute_by_minute(test_date, minute_data=minute_data)
            
            output = f.getvalue()
            # Log to file and print to console
            logger.info(output)
            print(output)
            
            # Extract key metrics
            lines = output.split('\n')
            trade_executed = False
            for line in lines:
                if 'Entry Credit:' in line:
                    trade_executed = True
                if 'Net P&L:' in line and trade_executed:
                    try:
                        net_pnl_str = line.split('₹')[1].strip()
                        net_pnl = float(net_pnl_str.replace(',', ''))
                        results.append({
                            'date': test_date,
                            'net_pnl': net_pnl,
                            'executed': True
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
                        results.append({
                            'date': test_date,
                            'net_pnl': 0,
                            'executed': False,
                            'reason': line.split(':')[-1].strip() if ':' in line else 'Skipped'
                        })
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
            print(error_msg)
            results.append({
                'date': test_date,
                'net_pnl': 0,
                'executed': False,
                'reason': f'Error: {str(e)[:50]}'
            })
    
    # Summary
    summary = "\n" + "=" * 80 + "\nSUMMARY - LAST 5 DAYS\n" + "=" * 80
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
        
        pnl_msg = f"\n💰 P&L SUMMARY\nTotal Net P&L: ₹{total_pnl:,.2f}\nWinning trades: {len(wins)} ({len(wins)/len(executed_trades)*100:.1f}%)\nLosing trades: {len(losses)}\nAverage P&L per trade: ₹{total_pnl/len(executed_trades):,.2f}"
        if wins:
            pnl_msg += f"\nBest trade: ₹{max(w['net_pnl'] for w in wins):,.2f}"
        if losses:
            pnl_msg += f"\nWorst trade: ₹{min(l['net_pnl'] for l in losses):,.2f}"
        logger.info(pnl_msg)
        print(pnl_msg)
    
    if skipped_trades:
        skipped_msg = "\n⏸️  SKIPPED TRADES"
        for r in skipped_trades:
            reason = r.get('reason', 'Unknown')
            skipped_msg += f"\n  {r['date']}: {reason}"
        logger.info(skipped_msg)
        print(skipped_msg)
    
    detail_header = f"\n{'='*80}\nDETAILED RESULTS\n{'='*80}\n{'Date':<12} {'Status':<15} {'Net P&L':<15}\n{'-' * 80}"
    logger.info(detail_header)
    print(detail_header)
    
    for r in results:
        status = "✅ EXECUTED" if r.get('executed') else f"⏸️  {r.get('reason', 'SKIPPED')}"
        pnl_str = f"₹{r['net_pnl']:,.2f}" if r.get('executed') else "-"
        detail_line = f"{r['date']:<12} {status:<15} {pnl_str:<15}"
        logger.info(detail_line)
        print(detail_line)
    
    footer = "=" * 80 + f"\n\nTest completed. Log saved to: {log_file}\n"
    logger.info(footer)
    print(footer)


if __name__ == "__main__":
    test_last_5_days()

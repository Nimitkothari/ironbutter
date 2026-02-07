#!/usr/bin/env python3
"""
Compare backtest results with and without LLM filter
"""
import subprocess
import sys
from pathlib import Path
import pandas as pd
from datetime import date, timedelta

def run_backtest(llm_filter=None, output_file=None):
    """Run backtest and return results summary."""
    cmd = ['python', 'scripts/backtest.py', '--years', '0.5', '-v']
    if llm_filter:
        cmd.extend(['--llm-filter', llm_filter])
    if output_file:
        cmd.extend(['-o', output_file])
    
    print(f"\n{'='*60}")
    print(f"Running backtest: {'No LLM filter' if not llm_filter else f'LLM filter={llm_filter}'}")
    print('='*60)
    
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=Path(__file__).parent.parent)
    
    if result.returncode != 0:
        print(f"ERROR: Backtest failed\n{result.stderr}")
        return None
    
    # Parse results from stdout
    lines = result.stdout.split('\n')
    summary = {}
    for i, line in enumerate(lines):
        if 'Total trades:' in line:
            summary['total_trades'] = int(line.split()[-1])
        elif 'Winning trades:' in line:
            parts = line.split()
            summary['winning_trades'] = int(parts[2])
            summary['win_rate'] = float(parts[3].strip('()%'))
        elif 'Losing trades:' in line:
            summary['losing_trades'] = int(line.split()[-1])
        elif 'Total P&L:' in line:
            pnl_str = line.split('₹')[-1].replace(',', '')
            summary['total_pnl'] = float(pnl_str)
        elif 'Avg P&L/trade:' in line:
            pnl_str = line.split('₹')[-1].replace(',', '')
            summary['avg_pnl'] = float(pnl_str)
        elif 'Max single win:' in line:
            pnl_str = line.split('₹')[-1].replace(',', '')
            summary['max_win'] = float(pnl_str)
        elif 'Max single loss:' in line:
            pnl_str = line.split('₹')[-1].replace(',', '')
            summary['max_loss'] = float(pnl_str)
        elif 'Max drawdown:' in line:
            pnl_str = line.split('₹')[-1].replace(',', '')
            summary['max_drawdown'] = float(pnl_str)
        elif 'LLM skipped:' in line:
            summary['llm_skipped'] = int(line.split()[-2])
    
    return summary, result.stdout

def compare_results(no_llm, with_llm_avoid, with_llm_strict):
    """Compare and display results."""
    print("\n" + "="*80)
    print("BACKTEST COMPARISON")
    print("="*80)
    print(f"{'Metric':<25} {'No LLM':<20} {'LLM (AVOID)':<20} {'LLM (STRICT)':<20}")
    print("-"*80)
    
    metrics = [
        ('Total trades', 'total_trades'),
        ('Winning trades', 'winning_trades'),
        ('Win rate (%)', 'win_rate'),
        ('Losing trades', 'losing_trades'),
        ('Total P&L (₹)', 'total_pnl'),
        ('Avg P&L/trade (₹)', 'avg_pnl'),
        ('Max single win (₹)', 'max_win'),
        ('Max single loss (₹)', 'max_loss'),
        ('Max drawdown (₹)', 'max_drawdown'),
    ]
    
    for label, key in metrics:
        no_val = no_llm.get(key, 0) if no_llm else 'N/A'
        avoid_val = with_llm_avoid.get(key, 0) if with_llm_avoid else 'N/A'
        strict_val = with_llm_strict.get(key, 0) if with_llm_strict else 'N/A'
        
        if isinstance(no_val, float):
            print(f"{label:<25} {no_val:>18,.0f} {avoid_val:>18,.0f} {strict_val:>18,.0f}")
        else:
            print(f"{label:<25} {str(no_val):>18} {str(avoid_val):>18} {str(strict_val):>18}")
    
    if with_llm_avoid:
        print(f"{'LLM skipped (AVOID)':<25} {'-':>18} {with_llm_avoid.get('llm_skipped', 0):>18} {'-':>18}")
    if with_llm_strict:
        print(f"{'LLM skipped (AVOID+CAUTION)':<25} {'-':>18} {'-':>18} {with_llm_strict.get('llm_skipped', 0):>18}")
    
    print("="*80)
    
    # Calculate improvements
    if no_llm and with_llm_strict:
        pnl_diff = with_llm_strict.get('total_pnl', 0) - no_llm.get('total_pnl', 0)
        win_rate_diff = with_llm_strict.get('win_rate', 0) - no_llm.get('win_rate', 0)
        trades_diff = with_llm_strict.get('total_trades', 0) - no_llm.get('total_trades', 0)
        
        print(f"\nSTRICT vs NO LLM:")
        print(f"  P&L difference: ₹{pnl_diff:+,.0f} ({pnl_diff/no_llm.get('total_pnl', 1)*100:+.1f}%)")
        print(f"  Win rate change: {win_rate_diff:+.1f}%")
        print(f"  Trades difference: {trades_diff:+d}")

def main():
    print("Comparing backtest results with and without LLM filter...")
    
    # Run backtests
    no_llm_summary, no_llm_output = run_backtest(llm_filter=None, output_file='backtest_no_llm.csv')
    if not no_llm_summary:
        print("Failed to run backtest without LLM filter")
        return 1
    
    with_llm_avoid_summary, avoid_output = run_backtest(llm_filter='avoid', output_file='backtest_avoid.csv')
    if not with_llm_avoid_summary:
        print("Failed to run backtest with LLM filter (avoid)")
        return 1
    
    with_llm_strict_summary, strict_output = run_backtest(llm_filter='strict', output_file='backtest_strict.csv')
    if not with_llm_strict_summary:
        print("Failed to run backtest with LLM filter (strict)")
        return 1
    
    # Compare
    compare_results(no_llm_summary, with_llm_avoid_summary, with_llm_strict_summary)
    
    # Save full outputs
    with open('backtest_comparison.log', 'w') as f:
        f.write("="*80 + "\n")
        f.write("NO LLM FILTER\n")
        f.write("="*80 + "\n")
        f.write(no_llm_output)
        f.write("\n\n" + "="*80 + "\n")
        f.write("LLM FILTER: AVOID\n")
        f.write("="*80 + "\n")
        f.write(avoid_output)
        f.write("\n\n" + "="*80 + "\n")
        f.write("LLM FILTER: STRICT\n")
        f.write("="*80 + "\n")
        f.write(strict_output)
    
    print(f"\nFull outputs saved to: backtest_comparison.log")
    print(f"CSV files: backtest_no_llm.csv, backtest_avoid.csv, backtest_strict.csv")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())

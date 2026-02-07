#!/usr/bin/env python3
"""
Extract and compare backtest results from log files or CSV files
"""
import re
import sys
from pathlib import Path
import pandas as pd

def extract_from_log(log_file):
    """Extract summary stats from backtest log file."""
    if not Path(log_file).exists():
        return None
    
    with open(log_file, 'r') as f:
        content = f.read()
    
    # Find the last BACKTEST RESULTS section
    sections = re.split(r'BACKTEST RESULTS', content)
    if len(sections) < 2:
        return None
    
    last_section = sections[-1]
    
    summary = {}
    
    # Extract metrics
    m = re.search(r'Total trades:\s+(\d+)', last_section)
    if m:
        summary['total_trades'] = int(m.group(1))
    
    m = re.search(r'Winning trades:\s+(\d+)\s+\(([\d.]+)%\)', last_section)
    if m:
        summary['winning_trades'] = int(m.group(1))
        summary['win_rate'] = float(m.group(2))
    
    m = re.search(r'Losing trades:\s+(\d+)', last_section)
    if m:
        summary['losing_trades'] = int(m.group(1))
    
    m = re.search(r'Total P&L:\s+₹([\d,]+)', last_section)
    if m:
        summary['total_pnl'] = float(m.group(1).replace(',', ''))
    
    m = re.search(r'Avg P&L/trade:\s+₹([\d,]+)', last_section)
    if m:
        summary['avg_pnl'] = float(m.group(1).replace(',', ''))
    
    m = re.search(r'Max single win:\s+₹([\d,]+)', last_section)
    if m:
        summary['max_win'] = float(m.group(1).replace(',', ''))
    
    m = re.search(r'Max single loss:\s+₹([\d,-]+)', last_section)
    if m:
        summary['max_loss'] = float(m.group(1).replace(',', '').replace('-', '-'))
    
    m = re.search(r'Max drawdown:\s+₹([\d,]+)', last_section)
    if m:
        summary['max_drawdown'] = float(m.group(1).replace(',', ''))
    
    m = re.search(r'LLM skipped:\s+(\d+)', last_section)
    if m:
        summary['llm_skipped'] = int(m.group(1))
    
    # Extract spread counts
    m = re.search(r'Put spreads:\s+(\d+)\s+\|\s+Call spreads:\s+(\d+)', last_section)
    if m:
        summary['put_spreads'] = int(m.group(1))
        summary['call_spreads'] = int(m.group(2))
    
    return summary

def extract_from_csv(csv_file):
    """Extract summary stats from CSV file."""
    if not Path(csv_file).exists():
        return None
    
    df = pd.read_csv(csv_file)
    
    summary = {
        'total_trades': len(df),
        'winning_trades': (df['pnl'] > 0).sum(),
        'losing_trades': (df['pnl'] <= 0).sum(),
        'total_pnl': df['pnl'].sum(),
        'avg_pnl': df['pnl'].mean(),
        'max_win': df['pnl'].max(),
        'max_loss': df['pnl'].min(),
        'max_drawdown': abs(df['cumulative_pnl'].min()) if 'cumulative_pnl' in df.columns else 0,
        'put_spreads': (df['spread_type'] == 'PUT').sum() if 'spread_type' in df.columns else 0,
        'call_spreads': (df['spread_type'] == 'CALL').sum() if 'spread_type' in df.columns else 0,
    }
    
    if summary['total_trades'] > 0:
        summary['win_rate'] = (summary['winning_trades'] / summary['total_trades']) * 100
    else:
        summary['win_rate'] = 0
    
    return summary

def compare_summaries(results_dict):
    """Display comparison table."""
    print("\n" + "="*90)
    print("BACKTEST COMPARISON")
    print("="*90)
    
    # Header
    headers = ['Metric']
    for name in results_dict.keys():
        headers.append(name)
    print(f"{headers[0]:<30} " + "".join(f"{h:>18}" for h in headers[1:]))
    print("-"*90)
    
    # Get all unique metrics
    all_metrics = set()
    for summary in results_dict.values():
        if summary:
            all_metrics.update(summary.keys())
    
    # Filter out llm_skipped for now (will add separately)
    metrics_to_show = [
        ('total_trades', 'Total trades'),
        ('winning_trades', 'Winning trades'),
        ('win_rate', 'Win rate (%)'),
        ('losing_trades', 'Losing trades'),
        ('total_pnl', 'Total P&L (₹)'),
        ('avg_pnl', 'Avg P&L/trade (₹)'),
        ('max_win', 'Max single win (₹)'),
        ('max_loss', 'Max single loss (₹)'),
        ('max_drawdown', 'Max drawdown (₹)'),
        ('put_spreads', 'Put spreads'),
        ('call_spreads', 'Call spreads'),
    ]
    
    for key, label in metrics_to_show:
        if key not in all_metrics:
            continue
        
        row = [label]
        for name in results_dict.keys():
            val = results_dict[name].get(key) if results_dict[name] else None
            if val is None:
                row.append('N/A')
            elif isinstance(val, float):
                row.append(f"{val:,.0f}")
            else:
                row.append(str(val))
        
        print(f"{row[0]:<30} " + "".join(f"{v:>18}" for v in row[1:]))
    
    # LLM skipped (if available)
    has_llm_skipped = any(r and 'llm_skipped' in r for r in results_dict.values())
    if has_llm_skipped:
        row = ['LLM skipped days']
        for name in results_dict.keys():
            val = results_dict[name].get('llm_skipped') if results_dict[name] else None
            row.append(str(val) if val is not None else '-')
        print(f"{row[0]:<30} " + "".join(f"{v:>18}" for v in row[1:]))
    
    print("="*90)
    
    # Calculate improvements if we have baseline
    baseline_name = None
    for name in ['No LLM', 'no_llm', 'baseline']:
        if name in results_dict and results_dict[name]:
            baseline_name = name
            break
    
    if baseline_name and len(results_dict) > 1:
        baseline = results_dict[baseline_name]
        print("\nIMPROVEMENTS vs BASELINE:")
        print("-"*90)
        
        for name, summary in results_dict.items():
            if name == baseline_name or not summary:
                continue
            
            pnl_diff = summary.get('total_pnl', 0) - baseline.get('total_pnl', 0)
            win_rate_diff = summary.get('win_rate', 0) - baseline.get('win_rate', 0)
            trades_diff = summary.get('total_trades', 0) - baseline.get('total_trades', 0)
            
            print(f"\n{name}:")
            if baseline.get('total_pnl'):
                pnl_pct = (pnl_diff / abs(baseline.get('total_pnl', 1))) * 100
                print(f"  P&L: ₹{pnl_diff:+,.0f} ({pnl_pct:+.1f}%)")
            print(f"  Win rate: {win_rate_diff:+.1f}%")
            print(f"  Trades: {trades_diff:+d}")

def main():
    base_dir = Path(__file__).parent.parent
    
    # Try to find existing results
    results = {}
    
    # Check for CSV files
    no_llm_csv = base_dir / 'backtest_no_llm.csv'
    avoid_csv = base_dir / 'backtest_avoid.csv'
    strict_csv = base_dir / 'backtest_strict.csv'
    
    # Check for log files
    no_llm_log = base_dir / 'backtest_no_llm.log'
    strict_log = base_dir / 'backtest_strict.log'
    
    # Extract from CSV if available, else try log
    if no_llm_csv.exists():
        results['No LLM'] = extract_from_csv(no_llm_csv)
    elif no_llm_log.exists():
        results['No LLM'] = extract_from_log(no_llm_log)
    
    if avoid_csv.exists():
        results['LLM (AVOID)'] = extract_from_csv(avoid_csv)
    
    if strict_csv.exists():
        results['LLM (STRICT)'] = extract_from_csv(strict_csv)
    elif strict_log.exists():
        results['LLM (STRICT)'] = extract_from_log(strict_log)
    
    # Also check the original backtest_results.csv (might be no-LLM)
    orig_csv = base_dir / 'backtest_results.csv'
    if orig_csv.exists() and 'No LLM' not in results:
        results['No LLM'] = extract_from_csv(orig_csv)
    
    if not results:
        print("ERROR: No backtest results found.")
        print("Expected files:")
        print("  - backtest_no_llm.csv or backtest_no_llm.log")
        print("  - backtest_strict.csv or backtest_strict.log")
        print("\nTo generate results, run:")
        print("  python scripts/backtest.py --years 0.5 -o backtest_no_llm.csv")
        print("  python scripts/backtest.py --years 0.5 --llm-filter strict -o backtest_strict.csv")
        return 1
    
    compare_summaries(results)
    return 0

if __name__ == "__main__":
    sys.exit(main())

# 9:20 AM Credit Spread Trading System

An automated options trading system that executes a **single credit spread** on NIFTY at 9:20 AM IST daily. The spread direction is auto-selected based on market gap at open.

## Features

- **Fully Automated** - No manual intervention required
- **Adaptive Strategy** - Selects Put or Call spread based on gap direction
- **Risk Managed** - Capped maximum loss with hedge protection
- **Enhanced Filters** - Gap filter, minimum credit, credit/risk ratio
- **Early Profit Exit** - Locks in 60% of max profit when reached
- **Stop Loss** - Automatic exit at 35% of max loss
- **Time Exit** - Auto-closes at 3:15 PM IST
- **Telegram Alerts** - Real-time notifications for all events
- **Daily Reports** - EOD summary with P&L breakdown
- **Minute-Level Backtesting** - Realistic simulation with minute-by-minute monitoring

## Strategy Overview

| Condition | Spread Type | Rationale |
|-----------|-------------|-----------|
| Gap UP > 50 pts | Put Credit Spread | Expect pullback |
| Gap DOWN > 50 pts | Call Credit Spread | Expect bounce |
| Flat (±50 pts) | Put Credit Spread | Slight bullish bias |

### Enhanced Filters

| Filter | Threshold | Purpose |
|--------|-----------|---------|
| Extreme Gap | > 200 pts | Skip highly volatile opens |
| Minimum Credit | > ₹15 per unit | Ensure worthwhile trades |
| Credit/Risk Ratio | > 10% | Favorable risk-reward only |

## Requirements

- **Capital**: ~₹55,000 minimum
- **Broker**: Zerodha (Kite Connect API)
- **Server**: Oracle Cloud Free Tier VM (or any Linux server)
- **Python**: 3.8+

## Quick Start

1. **Clone & Setup**
   ```bash
   git clone <repo-url>
   cd ironbutter
   pip3 install -r scripts/requirements.txt
   playwright install chromium
   ```

2. **Configure Credentials**
   ```bash
   cp scripts/.env.example scripts/.env
   # Edit .env with your credentials
   ```

3. **Test Connection**
   ```bash
   python3 scripts/telegram_notifier.py  # Test Telegram
   python3 scripts/auto_login.py         # Test login
   ```

4. **Run Backtest**
   ```bash
   python3 scripts/backtest_minute_level.py
   ```

5. **Test Last Month**
   ```bash
   python3 scripts/test_last_month.py
   ```

## Documentation

- [STRATEGY.md](STRATEGY.md) - Detailed strategy explanation
- [SETUP.md](SETUP.md) - Full setup instructions
- [TRADING_CHARGES.md](TRADING_CHARGES.md) - Zerodha charges breakdown
- [WHAT_IS_TRADED.md](WHAT_IS_TRADED.md) - What instruments are bought/sold

## File Structure

```
ironbutter/
├── README.md                 # This file
├── STRATEGY.md               # Strategy documentation
├── SETUP.md                  # Setup instructions
├── TRADING_CHARGES.md        # Trading charges reference
├── WHAT_IS_TRADED.md         # Instrument explanation
├── .gitignore
├── setup_vm.sh               # VM setup script
├── logs/                     # Test execution logs
│   └── README.md
└── scripts/
    ├── requirements.txt      # Python dependencies
    ├── straddle_920.py       # Main live trading script (enhanced)
    ├── straddle_920_original.py  # Original strategy (backup)
    ├── backtest_minute_level.py  # Minute-level backtest engine
    ├── test_minute_stream.py     # Single-day minute visualizer
    ├── test_last_5_days.py       # 5-day test runner
    ├── test_last_month.py        # Monthly test runner with logging
    ├── auto_login.py         # Daily Kite login automation
    ├── telegram_notifier.py  # Telegram notifications
    └── daily_summary.py      # EOD report generator
```

## Typical Results (Minute-Level Backtest)

| Metric | Value |
|--------|-------|
| Total Net P&L (1 month) | ~₹15,500 |
| Win Rate | ~67% |
| Average P&L per trade | ~₹1,035 |
| Best trade | ~₹5,234 |
| Worst trade | ~₹-2,000 |
| Early Profit exits | ~20% |
| Stop Loss exits | ~13% |
| Time exits | ~67% |

## Disclaimer

This is an educational project. Options trading involves significant risk. Past performance does not guarantee future results. Use at your own risk. The author is not responsible for any financial losses.

## License

MIT License - Feel free to modify and use.

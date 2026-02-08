# Trading Charges in Backtest

## Overview

The optimized backtest now includes **real-world trading charges** from Zerodha to provide accurate P&L calculations.

## Charges Included

### 1. Brokerage
- **Rate:** ₹20 per executed order
- **Per Trade:** ₹80 (4 orders: entry sell, entry buy, exit buy, exit sell)

### 2. STT (Securities Transaction Tax)
- **Rate:** 0.1% on premium for selling options
- **Applied on:** Entry credit (selling ATM option)

### 3. Transaction Charges (NSE)
- **Rate:** 0.03503% on premium
- **Applied on:** Both entry and exit premium

### 4. SEBI Charges
- **Rate:** ₹10 per crore = 0.00001% on premium
- **Applied on:** Both entry and exit premium

### 5. Stamp Duty
- **Rate:** 0.003% on buy side premium
- **Applied on:** Buy side premium (entry buy OTM + exit buy ATM)

### 6. GST
- **Rate:** 18% on (brokerage + SEBI charges + transaction charges)
- **Applied on:** Sum of brokerage, SEBI, and transaction charges

## Example Calculation

**Trade Details:**
- Entry Credit: ₹50 per unit
- Exit Spread: ₹20 per unit (profit)
- Quantity: 65 units

**Charges Breakdown:**
```
Brokerage:         ₹80.00  (4 orders × ₹20)
STT:               ₹3.25   (0.1% × ₹50 × 65)
Transaction:      ₹1.59   (0.03503% × ₹70 × 65)
SEBI:              ₹0.00   (negligible)
Stamp Duty:        ₹0.07   (0.003% × ₹35 × 65)
GST Base:          ₹81.59  (brokerage + SEBI + transaction)
GST:               ₹14.69  (18% × ₹81.59)
─────────────────────────────────────────
Total Charges:     ₹99.60
```

**P&L:**
```
Gross P&L:         ₹1,950  ((₹50 - ₹20) × 65)
Trading Charges:   ₹99.60
─────────────────────────────────────────
Net P&L:           ₹1,850
```

## Impact on Strategy Performance

### Without Charges (Original):
- Total P&L: ₹29,562
- Win Rate: 59.8%

### With Charges (Realistic):
- Gross P&L: ₹29,562
- Trading Charges: ₹11,757
- **Net P&L: ₹17,807**
- Win Rate: 59.0%

**Impact:** Charges reduce P&L by **39.8%** (₹11,757 / ₹29,562)

## Average Charges Per Trade

- **Average:** ₹100 per trade
- **Range:** ₹97 - ₹106 (varies with premium)

## How to Disable Charges

To run backtest without charges (for comparison):

```python
# In backtest_optimized.py
INCLUDE_CHARGES = False
```

Or use the original `backtest.py` script.

## Key Takeaways

1. **Charges are significant:** ~₹100 per trade
2. **Impact on P&L:** Reduces profits by ~40%
3. **Still profitable:** Net P&L remains positive (₹17,807)
4. **Realistic:** Provides accurate real-world performance estimate

## Notes

- Charges are calculated based on Zerodha's 2025 rates
- All charges are deducted from gross P&L
- Stop-loss trades still incur full charges
- Charges vary slightly based on premium amounts

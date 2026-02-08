# What Is Being Traded?

## Important: It's NOT Stocks!

The strategy trades **NIFTY Index Options** using **Credit Spreads** - not individual stocks.

---

## What is a Credit Spread?

A **Credit Spread** is an options strategy that involves:
1. **SELLING** one option (receive premium)
2. **BUYING** another option (pay premium, acts as hedge)

**Net Result:** You receive a **credit** (net premium) upfront.

---

## Example Trade Breakdown

### Scenario: Gap UP (+98.8 points)

**Date:** August 13, 2025  
**NIFTY Price:** ~24,600  
**Gap:** +98.8 points (market gapped UP)

### What We Do:

#### Step 1: SELL ATM PUT Option
- **Strike:** 24,600 (At-The-Money)
- **Type:** PUT (PE)
- **Action:** SELL
- **Premium Received:** ~₹52.00 per unit
- **Purpose:** Collect premium, bet market won't fall

#### Step 2: BUY OTM PUT Option
- **Strike:** 24,450 (Out-The-Money, 150 points below)
- **Type:** PUT (PE)
- **Action:** BUY
- **Premium Paid:** ~₹5.00 per unit
- **Purpose:** Hedge/protection (limits max loss)

### Net Result:
- **Credit Received:** ₹52.00 - ₹5.00 = **₹47.00 per unit**
- **Total Credit:** ₹47.00 × 65 units = **₹3,055**
- **Max Loss:** Capped at 150 points = ₹9,750 (if NIFTY falls below 24,450)

---

## Two Types of Spreads

### 1. PUT Credit Spread (Gap UP or Flat)

**When:** Gap > +50 points OR gap within ±50 points

**What We Do:**
- **SELL** ATM PUT (strike = current price rounded to 50)
- **BUY** OTM PUT (strike = ATM - 150 points)

**Profit When:** NIFTY stays flat or goes UP

**Example:**
```
NIFTY at 24,600
→ SELL 24,600 PE (receive ₹52)
→ BUY 24,450 PE (pay ₹5)
→ Net Credit: ₹47
```

### 2. CALL Credit Spread (Gap DOWN)

**When:** Gap < -50 points

**What We Do:**
- **SELL** ATM CALL (strike = current price rounded to 50)
- **BUY** OTM CALL (strike = ATM + 150 points)

**Profit When:** NIFTY stays flat or goes DOWN

**Example:**
```
NIFTY at 24,900
→ SELL 24,900 CE (receive ₹50)
→ BUY 25,050 CE (pay ₹5)
→ Net Credit: ₹45
```

---

## Key Details

### Instrument
- **NIFTY Index Options** (not stocks)
- Weekly expiry options (Thursday expiry)
- Strike prices in multiples of 50

### Quantity
- **65 units** = 1 lot of NIFTY
- This is the standard lot size for NIFTY options

### Strike Selection
- **ATM Strike:** Current NIFTY price rounded to nearest 50
  - Example: NIFTY at 24,607 → ATM = 24,600
- **OTM Strike:** ATM ± 150 points
  - PUT spread: OTM = ATM - 150
  - CALL spread: OTM = ATM + 150

### Timing
- **Entry:** 9:20 AM IST (after market opens)
- **Exit:** 3:15 PM IST (before market closes)
- **Duration:** ~6 hours (intraday)

---

## Visual Example

### PUT Credit Spread (Gap UP)

```
NIFTY Price: 24,600
Gap: +98.8 points

┌─────────────────────────────────────────┐
│  SELL PUT 24,600 (ATM)                  │
│  → Receive ₹52 premium                   │
│  → Profit if NIFTY > 24,600             │
└─────────────────────────────────────────┘
           ↓
┌─────────────────────────────────────────┐
│  BUY PUT 24,450 (OTM, hedge)            │
│  → Pay ₹5 premium                        │
│  → Limits loss if NIFTY < 24,450        │
└─────────────────────────────────────────┘

Net Credit: ₹47 per unit
Total Credit: ₹3,055 (65 units)
Max Loss: ₹9,750 (if NIFTY < 24,450)
```

---

## Why Credit Spreads?

### Advantages:
1. **Receive Premium Upfront** - Money comes in immediately
2. **Limited Risk** - Max loss is capped (strike difference)
3. **Higher Win Rate** - Profit if market stays flat or moves favorably
4. **Lower Margin** - Spreads require less margin than naked options

### How We Profit:
- **Best Case:** Market moves in our favor → Keep full credit
- **Good Case:** Market stays flat → Keep most of credit
- **Worst Case:** Market moves against us → Lose up to max loss (capped)

---

## Summary

**What's Being Traded:**
- ✅ NIFTY Index Options (PUTs and CALLs)
- ✅ Credit Spreads (sell one, buy one)
- ✅ Weekly expiry options
- ✅ 65 units per trade (1 lot)

**What's NOT Being Traded:**
- ❌ Individual stocks
- ❌ Futures
- ❌ Single options (naked)

**Strategy:**
- Sell ATM option (receive premium)
- Buy OTM option (hedge/protection)
- Net credit upfront
- Profit if market stays flat or moves favorably

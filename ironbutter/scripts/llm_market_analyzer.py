#!/usr/bin/env python3
"""
LLM Market Analyzer for 9:20 Credit Spread Strategy
==================================================
Uses an LLM to analyze market context (news, sentiment, macro) as an optional
filter before executing the daily credit spread.

WILL LLM ANALYSIS HELP PREDICTION?
----------------------------------
Pros:
  - Sentiment extraction from news/headlines
  - Macro event awareness (FOMC, RBI policy, earnings)
  - Pattern recognition in qualitative data
  - Risk flagging (e.g., "high volatility expected today")

Cons / Limitations:
  - LLMs are NOT trained for real-time price prediction
  - No access to live market data beyond what you feed
  - Can hallucinate or be overconfident
  - Lag: news may already be priced in
  - Best used as ONE input, not primary signal

Recommendation: Use as a discretionary filter (e.g., skip if LLM flags
"extreme risk" or "major event day"), not as primary entry signal.

Usage:
    python3 llm_market_analyzer.py                    # Analyze today
    python3 llm_market_analyzer.py --date 2025-02-06  # Specific date
    python3 llm_market_analyzer.py --dry-run          # Print prompt only
    python3 llm_market_analyzer.py --stream           # Stream output with reasoning

Requires in .env:
    NEWS_API_KEY      - From newsapi.org (free tier)
    NVIDIA_API_KEY    - From NVIDIA NIM API
"""

import argparse
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

# Add script dir for imports
sys.path.insert(0, str(Path(__file__).parent))

# Configuration
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_MODEL = "deepseek-ai/deepseek-v3.1-terminus"
PROMPT_TEMPLATE = """Rate NIFTY 9:20 credit spread for {date}. Data: prev close {prev_close:,.0f}, gap {gap} pts ({gap_pct:.2f}%), VIX {vix}. Headlines: {headlines}

Reply with ONLY these 2 lines:
RATING: <AVOID|CAUTION|NORMAL|FAVORABLE>
RATIONALE: <one sentence>
"""


def get_market_context(dt: date) -> dict:
    """Fetch basic market context for the given date."""
    try:
        import yfinance as yf
        end = dt
        start = dt - timedelta(days=5)
        data = yf.download('^NSEI', start=start, end=end, progress=False, auto_adjust=True)
        if data is not None and not data.empty:
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)
            prev_close = float(data['Close'].iloc[-2]) if len(data) >= 2 else float(data['Close'].iloc[-1])
            open_price = float(data['Open'].iloc[-1])
            gap = open_price - prev_close
            gap_pct = (gap / prev_close) * 100
            return {
                'prev_close': prev_close,
                'open': open_price,
                'gap': round(gap, 1),
                'gap_pct': gap_pct,
            }
    except Exception:
        pass
    return {'prev_close': 0, 'open': 0, 'gap': 0, 'gap_pct': 0}


def get_vix(dt: date) -> str:
    """Fetch India VIX if available."""
    try:
        import logging
        import warnings
        # Suppress yfinance "possibly delisted" / "Failed download" messages
        logging.getLogger("yfinance").setLevel(logging.CRITICAL)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            import yfinance as yf
            data = yf.download('^INDIAVIX', start=dt, end=dt, progress=False, auto_adjust=True)
        if data is not None and not data.empty:
            v = float(data['Close'].iloc[-1])
            return f"{v:.1f}"
    except Exception:
        pass
    return "N/A"


def get_headlines(dt: date, limit: int = 5) -> str:
    """Fetch India business/market headlines via News API. Supports historical dates."""
    api_key = os.getenv('NEWS_API_KEY')
    if not api_key:
        return "(No NEWS_API_KEY in .env. Get free key at newsapi.org)"

    try:
        import requests
        date_str = dt.strftime("%Y-%m-%d")
        # For historical dates, use everything endpoint with date filter
        if dt < date.today():
            url = "https://newsapi.org/v2/everything"
            params = {
                "q": "India stock market OR NIFTY",
                "from": date_str,
                "to": date_str,
                "language": "en",
                "sortBy": "relevancy",
                "pageSize": limit,
                "apiKey": api_key,
            }
        else:
            url = "https://newsapi.org/v2/top-headlines"
            params = {
                "country": "in",
                "category": "business",
                "pageSize": limit,
                "apiKey": api_key,
            }
        r = requests.get(url, params=params, timeout=10)
        data = r.json()

        if data.get("status") != "ok" or not data.get("articles"):
            url2 = "https://newsapi.org/v2/everything"
            params2 = {
                "q": "NIFTY India stock market",
                "language": "en",
                "sortBy": "publishedAt",
                "pageSize": limit,
                "apiKey": api_key,
            }
            if dt < date.today():
                params2["from"] = params2["to"] = date_str
            r2 = requests.get(url2, params=params2, timeout=10)
            data = r2.json()

        articles = data.get("articles", [])
        if not articles:
            return "(No headlines found)"

        lines = []
        for a in articles[:limit]:
            title = (a.get("title") or "").strip()
            if title and title != "[Removed]":
                lines.append(f"  - {title}")
        return "\n".join(lines) if lines else "(No headlines)"
    except Exception as e:
        return f"(News API error: {e})"


def call_llm(prompt: str, model: str = DEFAULT_MODEL, stream: bool = False, thinking: bool = True) -> str:
    """Call NVIDIA NIM API (DeepSeek v3.1 with optional thinking)."""
    api_key = os.getenv('NVIDIA_API_KEY')
    if not api_key:
        return "ERROR: No NVIDIA_API_KEY in environment. Add to .env"

    try:
        from openai import OpenAI
        client = OpenAI(base_url=NVIDIA_BASE_URL, api_key=api_key)
        if stream:
            return _call_llm_stream(client, prompt, model, thinking)
        return _call_llm_sync(client, prompt, model, thinking)
    except Exception as e:
        return f"ERROR: {e}"


def _call_llm_sync(client, prompt: str, model: str, thinking: bool) -> str:
    """Non-streaming call - collect full response."""
    messages = [
        {"role": "system", "content": "Output exactly 2 lines: RATING: and RATIONALE:. No other text."},
        {"role": "user", "content": prompt},
    ]
    kwargs = {"model": model, "messages": messages, "temperature": 0.2, "top_p": 0.7, "max_tokens": 200}
    if thinking:
        kwargs["extra_body"] = {"chat_template_kwargs": {"thinking": True}}
    resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content.strip()


def _call_llm_stream(client, prompt: str, model: str, thinking: bool) -> str:
    """Streaming call with reasoning_content (thinking) output."""
    messages = [
        {"role": "system", "content": "Output exactly 2 lines: RATING: and RATIONALE:. No other text."},
        {"role": "user", "content": prompt},
    ]
    kwargs = {"model": model, "messages": messages, "temperature": 0.2, "top_p": 0.7, "max_tokens": 200, "stream": True}
    if thinking:
        kwargs["extra_body"] = {"chat_template_kwargs": {"thinking": True}}
    completion = client.chat.completions.create(**kwargs)
    full_content = []
    for chunk in completion:
        if not getattr(chunk, "choices", None):
            continue
        reasoning = getattr(chunk.choices[0].delta, "reasoning_content", None)
        if reasoning:
            print(reasoning, end="", flush=True)
        if chunk.choices and chunk.choices[0].delta.content is not None:
            c = chunk.choices[0].delta.content
            full_content.append(c)
            print(c, end="", flush=True)
    return "".join(full_content)


def gather_context(dt: date) -> tuple:
    """Fetch market context and build prompt. Returns (ctx, vix, headlines, prompt)."""
    ctx = get_market_context(dt)
    vix = get_vix(dt)
    headlines = get_headlines(dt)
    prompt = PROMPT_TEMPLATE.format(
        date=dt.strftime('%Y-%m-%d'),
        day_name=dt.strftime('%A'),
        prev_close=ctx['prev_close'],
        gap=ctx['gap'],
        gap_pct=ctx['gap_pct'],
        vix=vix,
        headlines=headlines,
    )
    return ctx, vix, headlines, prompt


def get_llm_rating(dt: date, thinking: bool = False) -> str:
    """Get LLM rating for a date. For backtest use - returns AVOID|CAUTION|NORMAL|FAVORABLE|UNKNOWN."""
    result = analyze(dt, dry_run=False, stream=False, model=DEFAULT_MODEL, thinking=thinking)
    return result.get("rating", "UNKNOWN")


def analyze(dt: date, dry_run: bool = False, stream: bool = False, model: str = DEFAULT_MODEL, thinking: bool = True) -> dict:
    """Run LLM analysis for the given date."""
    ctx, vix, headlines, prompt = gather_context(dt)

    if dry_run:
        return {'prompt': prompt, 'ctx': ctx, 'vix': vix}

    response = call_llm(prompt, model=model, stream=stream, thinking=thinking)
    return {
        'date': str(dt),
        'context': ctx,
        'vix': vix,
        'response': response,
        'rating': _parse_rating(response),
    }


def _parse_rating(response: str) -> str:
    """Extract RATING from LLM response."""
    # First try exact RATING: line
    for line in response.split('\n'):
        if line.strip().upper().startswith('RATING:'):
            val = line.split(':', 1)[-1].strip().upper()
            for r in ('AVOID', 'CAUTION', 'NORMAL', 'FAVORABLE'):
                if r in val:
                    return r
    # Fallback: search for any rating word in last 200 chars
    tail = response[-200:].upper()
    for r in ('AVOID', 'CAUTION', 'NORMAL', 'FAVORABLE'):
        if r in tail:
            return r
    return 'UNKNOWN'


def main():
    parser = argparse.ArgumentParser(description='LLM Market Analyzer for 9:20 Strategy')
    parser.add_argument('--date', type=str, help='Date (YYYY-MM-DD), default: today')
    parser.add_argument('--dry-run', action='store_true', help='Print prompt only, no LLM call')
    parser.add_argument('--stream', action='store_true', help='Stream output with reasoning (thinking)')
    parser.add_argument('--no-thinking', action='store_true', help='Disable thinking mode (faster, more direct)')
    parser.add_argument('--model', type=str, default=DEFAULT_MODEL, help='Model name')
    args = parser.parse_args()

    dt = date.today()
    if args.date:
        dt = date.fromisoformat(args.date)

    # Load .env if present
    env_path = Path(__file__).parent / '.env'
    if env_path.exists():
        from dotenv import load_dotenv
        load_dotenv(env_path)

    ctx, vix, headlines, prompt = gather_context(dt)

    if args.dry_run:
        print("=== PROMPT (dry-run) ===\n")
        print(prompt)
        return

    # Print header first so stream output appears between the dashes
    print("=" * 50)
    print("LLM MARKET ANALYSIS")
    print("=" * 50)
    print(f"Date: {dt}")
    print(f"Prev Close: {ctx['prev_close']:,.0f}")
    print(f"Gap: {ctx['gap']} pts ({ctx['gap_pct']:.2f}%)")
    print(f"VIX: {vix}")
    print("-" * 50)

    response = call_llm(prompt, model=args.model, stream=args.stream, thinking=not args.no_thinking)
    rating = _parse_rating(response)

    if not args.stream:
        print(response)
    print()
    print(f"Rating: {rating}")
    print("=" * 50)


if __name__ == "__main__":
    main()

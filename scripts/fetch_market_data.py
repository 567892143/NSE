#!/usr/bin/env python3
"""
NSE Pulse — Automated Pre-Market Brief Updater
Fetches latest Indian market indices, macro cues, classic Nifty pivots,
sectoral performance, top liquid NSE intraday movers, and market news catalysts
using free public sources (Yahoo Finance + Indian financial RSS feeds).
Writes output to data.json while preserving previous valid sections on timeout.
"""

from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
import yfinance as yf

IST = timezone(timedelta(hours=5, minutes=30))
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT_DIR / "data.json"

# Liquid Nifty 50 / F&O stocks tracked for intraday momentum & catalyst setups
WATCHLIST_UNIVERSE = [
    ("RELIANCE.NS", "RELIANCE", "Reliance Industries Ltd", "Energy"),
    ("HDFCBANK.NS", "HDFCBANK", "HDFC Bank Ltd", "Banking"),
    ("ICICIBANK.NS", "ICICIBANK", "ICICI Bank Ltd", "Banking"),
    ("AXISBANK.NS", "AXISBANK", "Axis Bank Ltd", "Banking"),
    ("KOTAKBANK.NS", "KOTAKBANK", "Kotak Mahindra Bank", "Banking"),
    ("SBIN.NS", "SBIN", "State Bank of India", "PSU Bank"),
    ("INFY.NS", "INFY", "Infosys Ltd", "IT"),
    ("TCS.NS", "TCS", "Tata Consultancy Services", "IT"),
    ("HCLTECH.NS", "HCLTECH", "HCL Technologies Ltd", "IT"),
    ("TECHM.NS", "TECHM", "Tech Mahindra Ltd", "IT"),
    ("BAJFINANCE.NS", "BAJFINANCE", "Bajaj Finance Ltd", "NBFC"),
    ("ULTRACEMCO.NS", "ULTRACEMCO", "UltraTech Cement Ltd", "Cement"),
    ("DRREDDY.NS", "DRREDDY", "Dr. Reddy's Laboratories", "Pharma"),
    ("SUNPHARMA.NS", "SUNPHARMA", "Sun Pharmaceutical Ind.", "Pharma"),
    ("COALINDIA.NS", "COALINDIA", "Coal India Ltd", "PSU / Energy"),
    ("TATAMOTORS.NS", "TATAMOTORS", "Tata Motors Ltd", "Auto"),
    ("M&M.NS", "M&M", "Mahindra & Mahindra", "Auto"),
    ("TRENT.NS", "TRENT", "Trent Ltd", "Consumer"),
    ("LT.NS", "LT", "Larsen & Toubro Ltd", "Infra"),
    ("BHARTIARTL.NS", "BHARTIARTL", "Bharti Airtel Ltd", "Telecom"),
]

RSS_FEEDS = [
    ("Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Economic Times Stocks", "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"),
    ("Livemint Markets", "https://www.livemint.com/rss/markets"),
]


def load_existing() -> dict[str, Any]:
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def safe_history(ticker: str, period: str = "5d") -> tuple[float, float, float, float, float] | None:
    """Returns (close, prev_close, open, high, low) for the latest completed/live bar."""
    try:
        df = yf.Ticker(ticker).history(period=period)
        if df is None or df.empty:
            return None
        last = df.iloc[-1]
        close = float(last["Close"])
        prev_close = float(df.iloc[-2]["Close"]) if len(df) >= 2 else float(last["Open"])
        op = float(last["Open"])
        hi = float(last["High"])
        lo = float(last["Low"])
        return close, prev_close, op, hi, lo
    except Exception:
        return None


def compute_pivots(high: float, low: float, close: float) -> list[dict[str, str]]:
    p = (high + low + close) / 3.0
    r1 = 2 * p - low
    s1 = 2 * p - high
    r2 = p + (high - low)
    s2 = p - (high - low)
    r3 = high + 2 * (p - low)
    s3 = low - 2 * (high - p)

    def fmt(val: float) -> str:
        return f"{val:,.0f}"

    return [
        {"label": "R3 Classic Pivot", "level": fmt(r3), "note": "Extreme upside resistance", "tone": "res"},
        {"label": "R2 Classic Pivot", "level": fmt(r2), "note": "Secondary resistance zone", "tone": "res"},
        {"label": "R1 Classic Pivot", "level": fmt(r1), "note": "Immediate upside hurdle", "tone": "res"},
        {"label": "Previous High", "level": fmt(high), "note": "Prior session high", "tone": "res"},
        {"label": "NIFTY 50 Spot Close", "level": f"{close:,.2f}", "note": "Last recorded close", "tone": "spot"},
        {"label": "Classic Pivot (P)", "level": fmt(p), "note": "Intraday bull/bear decision line", "tone": "pivot"},
        {"label": "S1 Classic Pivot", "level": fmt(s1), "note": "Immediate support zone", "tone": "sup"},
        {"label": "Previous Low", "level": fmt(low), "note": "Prior session low", "tone": "sup"},
        {"label": "S2 Classic Pivot", "level": fmt(s2), "note": "Deep support band", "tone": "sup"},
    ]


def fetch_kpis_and_pivots(existing: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, str]], dict[str, Any]]:
    specs = [
        ("^NSEI", "NIFTY 50", "", False),
        ("^BSESN", "BSE SENSEX", "", False),
        ("^NSEBANK", "BANK NIFTY", "", False),
        ("^INDIAVIX", "INDIA VIX", "", True),
        ("INR=X", "USD / INR", "₹", True),
        ("BZ=F", "BRENT CRUDE", "$", True),
    ]
    kpis: list[dict[str, Any]] = []
    pivots = existing.get("pivots", [])
    summary_meta: dict[str, Any] = {}

    for sym, label, prefix, invert_positive in specs:
        res = safe_history(sym)
        if not res:
            continue
        close, prev, op, hi, lo = res
        diff = close - prev
        pct = (diff / prev * 100.0) if prev else 0.0
        positive = (diff <= 0) if invert_positive else (diff >= 0)
        sign = "+" if diff >= 0 else ""
        kpis.append({
            "label": label,
            "value": f"{prefix}{close:,.2f}",
            "delta": f"{sign}{diff:,.2f} ({sign}{pct:.2f}%)",
            "positive": positive,
            "sub": f"Range {prefix}{lo:,.2f}–{prefix}{hi:,.2f}",
        })
        if sym == "^NSEI":
            pivots = compute_pivots(hi, lo, close)
            summary_meta["niftyClose"] = close
            summary_meta["niftyPct"] = pct
            summary_meta["niftyPivot"] = round((hi + lo + close) / 3.0)
        elif sym == "^NSEBANK":
            summary_meta["bankNiftyClose"] = close
            summary_meta["bankNiftyPct"] = pct
        elif sym == "^INDIAVIX":
            summary_meta["vix"] = close

    return (kpis if len(kpis) >= 3 else existing.get("kpis", [])), pivots, summary_meta


def fetch_intraday_stocks(existing: dict[str, Any]) -> list[dict[str, Any]]:
    movers = []
    for yf_sym, symbol, name, sector in WATCHLIST_UNIVERSE:
        res = safe_history(yf_sym)
        if not res:
            continue
        close, prev, op, hi, lo = res
        pct = ((close - prev) / prev * 100.0) if prev else 0.0
        bias = "Bullish" if pct >= 0.75 else ("Bearish" if pct <= -0.75 else "Catalyst Watch")
        note = f"Prior range ₹{lo:,.2f}–₹{hi:,.2f}; watch 15-min ORB above ₹{hi:,.2f} or below ₹{lo:,.2f}."
        movers.append({
            "id": symbol,
            "symbol": symbol,
            "name": name,
            "sector": sector,
            "ltp": round(close, 2),
            "change": round(pct, 2),
            "bias": bias,
            "note": note,
            "_abs": abs(pct),
        })

    if not movers:
        return existing.get("stocks", [])

    # Pick top 10 highest-momentum movers (absolute % change)
    movers.sort(key=lambda x: x["_abs"], reverse=True)
    top10 = movers[:10]
    for item in top10:
        item.pop("_abs", None)
    return top10


def classify_catalyst(text: str) -> tuple[str, str, str, list[str]]:
    lower = text.lower()
    if any(k in lower for k in ("rbi", "repo", "inflation", "cpi", "gdp", "mpc", "fed", "rate")):
        cat, impact = "Macro & RBI", "High"
    elif any(k in lower for k in ("sebi", "nse", "bse", "margin", "f&o", "expiry", "auction")):
        cat, impact = "SEBI Rules", "High"
    elif any(k in lower for k in ("crude", "brent", "oil", "dow", "nasdaq", "us ", "wall street", "rupee", "gold")):
        cat, impact = "Global & Commodities", "High"
    else:
        cat, impact = "Corporate", "Medium"

    if any(k in lower for k in ("surge", "rally", "jump", "approval", "nod", "win", "order", "buyback", "gain", "rise")):
        sentiment = "Bullish"
    elif any(k in lower for k in ("fall", "drop", "slump", "selloff", "loss", "cut", "penalty", "decline", "weak")):
        sentiment = "Bearish"
    else:
        sentiment = "Mixed / Structural"

    tickers = []
    for _, sym, name, _ in WATCHLIST_UNIVERSE:
        short_name = name.split()[0].lower()
        if sym.lower() in lower or (len(short_name) > 4 and short_name in lower):
            tickers.append(sym)
    if not tickers:
        tickers = ["NIFTY", "BANKNIFTY"] if cat in ("Macro & RBI", "SEBI Rules", "Global & Commodities") else ["NIFTY"]
    return cat, impact, sentiment, tickers[:4]


def strip_html(raw: str) -> str:
    return re.sub(r"<[^>]+>", "", raw or "").strip()


def fetch_catalysts(existing: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    headers = {"User-Agent": "NSE-Pulse-Bot/1.0"}

    for source_name, url in RSS_FEEDS:
        try:
            resp = requests.get(url, headers=headers, timeout=12)
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
            for node in root.findall(".//item")[:5]:
                title = strip_html(node.findtext("title", ""))
                link = (node.findtext("link", "") or "").strip()
                desc = strip_html(node.findtext("description", ""))
                if not title or title.lower() in seen_titles:
                    continue
                seen_titles.add(title.lower())
                cat, impact, sentiment, tickers = classify_catalyst(f"{title} {desc}")
                items.append({
                    "id": f"cat-{len(items)+1}",
                    "title": title,
                    "category": cat,
                    "impact": impact,
                    "sentiment": sentiment,
                    "summary": (desc[:260] + "...") if len(desc) > 260 else (desc or title),
                    "tickers": tickers,
                    "source": source_name,
                    "url": link or url,
                })
                if len(items) >= 8:
                    break
        except Exception:
            continue
        if len(items) >= 8:
            break

    return items if items else existing.get("catalysts", [])


def main() -> None:
    now_ist = datetime.now(IST)
    existing = load_existing()

    kpis, pivots, meta = fetch_kpis_and_pivots(existing)
    stocks = fetch_intraday_stocks(existing)
    catalysts = fetch_catalysts(existing)

    # Determine working scenario dynamically
    nifty_pct = meta.get("niftyPct", 0.0)
    vix = meta.get("vix", 15.0)
    if vix >= 20:
        scenario_badge = "RED — High Volatility"
    elif nifty_pct >= 0.45 and vix < 16:
        scenario_badge = "GREEN — Trend Follow-Through"
    else:
        scenario_badge = "YELLOW — Selective / Two-Way"

    payload = {
        **existing,
        "updatedAtIst": now_ist.strftime("%d %b %Y, %H:%M IST"),
        "sessionDate": now_ist.strftime("%A, %d %B %Y"),
        "scenarioBadge": scenario_badge,
        "niftyPivot": f"{meta['niftyPivot']:,}" if "niftyPivot" in meta else existing.get("niftyPivot", "25,781"),
        "kpis": kpis,
        "pivots": pivots,
        "stocks": stocks,
        "catalysts": catalysts,
    }

    DATA_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Updated {DATA_FILE} at {payload['updatedAtIst']} ({len(kpis)} KPIs, {len(catalysts)} catalysts, {len(stocks)} stocks).")


if __name__ == "__main__":
    main()

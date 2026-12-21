import os
from datetime import datetime, timedelta, timezone

import requests
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from streamlit_autorefresh import st_autorefresh

st.set_page_config(
    page_title="GoldSignal AI | XAUUSD",
    page_icon="🥇",
    layout="wide",
    initial_sidebar_state="collapsed",
)

API = "https://api.marketapi.app/v1"
# Shorter intraday windows help keep the newest bars inside the API response.
# Approximate request sizes: M1=720, M5=576, M15=480, H1=720 bars.
TFS = {
    "۱ دقیقه": ("M1", 0.5),
    "۵ دقیقه": ("M5", 2),
    "۱۵ دقیقه": ("M15", 5),
    "۱ ساعت": ("H1", 30),
    "۴ ساعت": ("H4", 92),
    "روزانه": ("D1", 365),
}

# Keep the page direction RTL, but preserve normal layout direction inside
# Streamlit columns so mobile columns cannot collapse into narrow vertical strips.
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Vazirmatn', sans-serif;
}
.stApp {
    background: radial-gradient(circle at 85% 0%, #14243a 0, #06111f 38%, #030914 100%);
    color: #edf3ff;
}
.main .block-container {
    direction: rtl;
    max-width: 1180px;
    padding: .8rem 1rem 1.2rem;
}
[data-testid="stHorizontalBlock"] {
    direction: ltr;
    flex-wrap: wrap;
    gap: .65rem;
}
[data-testid="stColumn"] {
    min-width: 0;
}
.hero, .panel {
    background: linear-gradient(120deg, #081321, #0d1d30);
    border: 1px solid #253b50;
    border-radius: 16px;
    padding: 14px;
    margin-bottom: 10px;
}
.gold { color: #ffbf26; font-weight: 700; }
.signal {
    border: 1px solid #00c995;
    border-radius: 14px;
    background: #08272b;
    padding: 13px;
    text-align: center;
}
.muted { color: #9eafc5; font-size: 11px; }
div[data-testid="stMetric"] {
    background: #071522;
    border: 1px solid #20384b;
    padding: 10px;
    border-radius: 11px;
    direction: rtl;
    text-align: right;
}
[data-testid="stMetricLabel"] { font-size: 12px !important; }
[data-testid="stMetricValue"] {
    font-size: 17px !important;
    direction: ltr;
    text-align: right;
    unicode-bidi: plaintext;
}
.stButton > button {
    background: linear-gradient(90deg, #f6ae18, #ffd45b);
    color: #17120a;
    border: 0;
    border-radius: 10px;
    font-weight: 700;
    min-height: 40px;
    font-size: 13px;
    width: 100%;
}
@media (max-width: 700px) {
    .main .block-container {
        padding-left: .65rem;
        padding-right: .65rem;
    }
    [data-testid="stHorizontalBlock"] {
        flex-wrap: wrap !important;
        gap: .55rem !important;
    }
    [data-testid="stColumn"] {
        min-width: min(100%, 245px) !important;
        flex: 1 1 245px !important;
    }
    [data-testid="stMetricValue"] {
        font-size: 16px !important;
    }
    .hero, .panel { padding: 11px; }
}
footer { visibility: hidden; }
</style>
""", unsafe_allow_html=True)


def api_key():
    key = os.getenv("MARKETAPI_KEY", "")
    try:
        key = key or st.secrets.get("MARKETAPI_KEY", "")
    except Exception:
        pass
    return key.strip()


def request_api(path, params, key):
    response = requests.get(
        API + path,
        params=params,
        timeout=15,
        headers={
            "Authorization": f"Bearer {key}",
            "User-Agent": "GoldSignalAI/2.1",
        },
    )
    response.raise_for_status()
    obj = response.json()
    if not isinstance(obj, dict) or obj.get("status") == "error":
        message = (
            obj.get("detail", obj.get("message", "پاسخ نامعتبر MarketAPI"))
            if isinstance(obj, dict)
            else "پاسخ نامعتبر"
        )
        raise ValueError(message)
    return obj


@st.cache_data(ttl=60, show_spinner=False)
def quote_data(key):
    obj = request_api("/prices/latest", {"symbols": "XAUUSD"}, key)
    rows = obj.get("data") or []
    if not rows:
        raise ValueError("قیمت زنده XAUUSD در پاسخ وجود ندارد.")

    quote = rows[0]
    bid_raw = quote.get("bid")
    ask_raw = quote.get("ask")
    last_raw = quote.get("last")

    bid = float(bid_raw) if bid_raw not in (None, "") else None
    ask = float(ask_raw) if ask_raw not in (None, "") else None
    last = float(last_raw) if last_raw not in (None, "") else None

    price = last
    if price is None and bid is not None and ask is not None:
        price = (bid + ask) / 2
    if price is None:
        price = bid if bid is not None else ask
    if price is None:
        raise ValueError("قیمت معتبر دریافت نشد.")

    return {
        "price": price,
        "bid": bid,
        "ask": ask,
        "time": quote.get("time"),
        "status": str(quote.get("status", "UNKNOWN")).upper(),
    }


@st.cache_data(ttl=300, show_spinner=False)
def candles_data(key, tf, days):
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    params = {
        "symbol": "XAUUSD",
        "timeframe": tf,
        "from": start.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "to": end.isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    obj = request_api("/bars", params, key)
    rows = obj.get("data") or obj.get("bars") or obj.get("results") or []
    if isinstance(rows, dict):
        rows = rows.get("bars") or rows.get("data") or []
    if not rows:
        raise ValueError(
            "کندل‌ها دریافت نشدند؛ دسترسی read:ohlcv و نماد XAUUSD را بررسی کنید."
        )

    frame = pd.DataFrame(rows)
    names = {
        "time": ("time", "t", "timestamp", "datetime"),
        "Open": ("open", "o"),
        "High": ("high", "h"),
        "Low": ("low", "l"),
        "Close": ("close", "c"),
    }
    for destination, candidates in names.items():
        source = next((name for name in candidates if name in frame.columns), None)
        if source is None:
            raise ValueError(
                "ساختار کندل ناشناخته است: " + ", ".join(map(str, frame.columns))
            )
        frame[destination] = frame[source]

    if pd.api.types.is_numeric_dtype(frame["time"]):
        unit = "ms" if float(frame["time"].dropna().iloc[-1]) > 1e11 else "s"
        frame["time"] = pd.to_datetime(frame["time"], unit=unit, utc=True)
    else:
        frame["time"] = pd.to_datetime(frame["time"], utc=True)

    for column in ("Open", "High", "Low", "Close"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")

    return (
        frame.dropna(subset=["time", "Open", "High", "Low", "Close"])
        .sort_values("time")
        .drop_duplicates("time")
        .set_index("time")[["Open", "High", "Low", "Close"]]
    )


def analyse(frame, scalp=False, current_price=None):
    x = frame.copy()
    x["EMA9"] = x.Close.ewm(span=9, adjust=False).mean()
    x["EMA21"] = x.Close.ewm(span=21, adjust=False).mean()
    x["EMA20"] = x.Close.ewm(span=20, adjust=False).mean()
    x["EMA50"] = x.Close.ewm(span=50, adjust=False).mean()

    delta = x.Close.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    x["RSI"] = (100 - 100 / (1 + up / down.replace(0, float("nan")))).fillna(50)

    macd = (
        x.Close.ewm(span=12, adjust=False).mean()
        - x.Close.ewm(span=26, adjust=False).mean()
    )
    x["MACD"] = macd
    x["MACD_SIGNAL"] = macd.ewm(span=9, adjust=False).mean()

    previous = x.Close.shift(1)
    true_range = pd.concat(
        [
            x.High - x.Low,
            (x.High - previous).abs(),
            (x.Low - previous).abs(),
        ],
        axis=1,
    ).max(axis=1)
    x["ATR"] = true_range.ewm(alpha=1 / 14, adjust=False).mean()

    last = x.iloc[-1]
    decision_price = float(current_price) if current_price is not None else float(last.Close)
    if scalp:
        bullish = sum([
            last.EMA9 > last.EMA21,
            decision_price > last.EMA9,
            last.MACD > last.MACD_SIGNAL,
            52 <= last.RSI <= 70,
        ])
        bearish = sum([
            last.EMA9 < last.EMA21,
            decision_price < last.EMA9,
            last.MACD < last.MACD_SIGNAL,
            30 <= last.RSI <= 48,
        ])
        stop_atr, target_multiples = 1.2, (1.0, 1.5, 2.0)
    else:
        bullish = sum([
            last.EMA20 > last.EMA50,
            decision_price > last.EMA20,
            last.MACD > last.MACD_SIGNAL,
            50 <= last.RSI <= 70,
        ])
        bearish = sum([
            last.EMA20 < last.EMA50,
            decision_price < last.EMA20,
            last.MACD < last.MACD_SIGNAL,
            30 <= last.RSI <= 50,
        ])
        stop_atr, target_multiples = 1.5, (1.5, 3, 4.5)

    side, score = (
        ("BUY", bullish)
        if bullish >= 3
        else (("SELL", bearish) if bearish >= 3 else ("WAIT", max(bullish, bearish)))
    )

    entry = decision_price
    atr = max(float(last.ATR), entry * 0.0005)
    direction = 1 if side == "BUY" else (-1 if side == "SELL" else 0)
    stop_loss = entry - direction * stop_atr * atr if direction else None
    targets = (
        [entry + direction * multiple * atr for multiple in target_multiples]
        if direction
        else []
    )

    return x, {
        "side": side,
        "confidence": score * 25,
        "entry": entry,
        "sl": stop_loss,
        "tps": targets,
        "rsi": float(last.RSI),
        "ema20": float(last.EMA20),
        "ema50": float(last.EMA50),
        "ema9": float(last.EMA9),
        "ema21": float(last.EMA21),
        "trend": (
            "صعودی" if (
                decision_price > (last.EMA9 if scalp else last.EMA20)
                and (last.EMA9 > last.EMA21 if scalp else last.EMA20 > last.EMA50)
            ) else (
                "نزولی" if (
                    decision_price < (last.EMA9 if scalp else last.EMA20)
                    and (last.EMA9 < last.EMA21 if scalp else last.EMA20 < last.EMA50)
                ) else "خنثی/نامشخص"
            )
        ),
    }


def detect_golden_levels(frame, current_price, max_levels=4):
    """Find nearby psychological round-number levels and confirmed swing zones."""
    recent = frame.tail(240).copy()
    if len(recent) < 10:
        return [], []

    atr = float((recent.High - recent.Low).rolling(14).mean().iloc[-1])
    if pd.isna(atr) or atr <= 0:
        atr = max(current_price * 0.001, 0.5)

    # Gold psychological prices: $5, $10, $25 and $50 increments.
    step = 5.0
    base = round(current_price / step) * step
    psychological = [base + i * step for i in range(-12, 13)]

    # Confirmed local swing highs/lows; use a small neighborhood to avoid noise.
    highs, lows = [], []
    window = 3
    high_values = recent.High.to_numpy()
    low_values = recent.Low.to_numpy()
    for i in range(window, len(recent) - window):
        if high_values[i] == max(high_values[i-window:i+window+1]):
            highs.append(float(high_values[i]))
        if low_values[i] == min(low_values[i-window:i+window+1]):
            lows.append(float(low_values[i]))

    def merge_levels(values, side):
        tolerance = max(atr * 0.22, current_price * 0.00035)
        clusters = []
        for value in sorted(values):
            if not clusters or abs(value - sum(clusters[-1]) / len(clusters[-1])) > tolerance:
                clusters.append([value])
            else:
                clusters[-1].append(value)
        levels = []
        for cluster in clusters:
            level = sum(cluster) / len(cluster)
            if (side == "support" and level < current_price) or (side == "resistance" and level > current_price):
                levels.append({"price": level, "touches": len(cluster)})
        levels.sort(key=lambda item: abs(item["price"] - current_price))
        return levels[:max_levels]

    supports = merge_levels(lows + [v for v in psychological if v < current_price], "support")
    resistances = merge_levels(highs + [v for v in psychological if v > current_price], "resistance")

    # Mark round levels explicitly and rank confluence using repeated swing touches.
    for collection in (supports, resistances):
        for item in collection:
            item["golden"] = abs(item["price"] / 5 - round(item["price"] / 5)) < 0.015
            item["strength"] = min(100, 45 + item["touches"] * 12 + (15 if item["golden"] else 0))
    return supports, resistances


# Conservative spacing settings for limit ideas (price units = USD per ounce).
LIMIT_RULE_VERSION = 2
LIMIT_MIN_ENTRY_DISTANCE = 2.0
LIMIT_MIN_PAIR_SPACING = 5.0
LIMIT_ENTRY_ATR = 1.25
LIMIT_PAIR_ATR = 2.5

def build_limit_setups(frame, supports, resistances, current_price):
    """Choose separated limit ideas; these are not broker orders."""
    atr = float(frame["ATR"].iloc[-1])
    if not pd.notna(atr) or atr <= 0:
        return []
    min_distance = max(LIMIT_ENTRY_ATR * atr, LIMIT_MIN_ENTRY_DISTANCE)
    max_distance = max(4.0 * atr, min_distance)
    setups = []
    for side, levels, direction, zone in (
        ("BUY LIMIT", supports, 1, "حمایت"),
        ("SELL LIMIT", resistances, -1, "مقاومت"),
    ):
        candidates = []
        for level in levels:
            entry = float(level["price"])
            distance = (current_price - entry) * direction
            if (min_distance <= distance <= max_distance
                    and int(level.get("strength", 0)) >= 60):
                candidates.append((level, distance))
        if not candidates:
            continue
        level, _ = max(candidates, key=lambda x: (x[0]["strength"], -x[1]))
        entry = float(level["price"])
        risk = max(1.2 * atr, entry * 0.0004)
        setups.append({
            "side": side, "entry": entry, "sl": entry - direction * risk,
            "tps": [entry + direction * risk * m for m in (2, 2.5, 3)],
            "zone": zone, "strength": level["strength"],
            "rule_version": LIMIT_RULE_VERSION,
        })
    # If both entries are too close, keep the stronger zone only.
    # A tie is resolved by proximity to current price, not by trade direction.
    spacing = max(LIMIT_MIN_PAIR_SPACING, LIMIT_PAIR_ATR * atr)
    if len(setups) == 2 and abs(setups[0]["entry"] - setups[1]["entry"]) < spacing:
        setups = [max(setups, key=lambda z: (z["strength"], -abs(z["entry"] - current_price)))]
    return setups


def money(value):
    return f"{value:,.2f}" if value is not None else "—"


st.markdown(
    '<div class="hero"><b style="font-size:21px">سیگنال هوشمند '
    '<span class="gold">طلا</span></b><br>'
    '<span class="muted">سامانه تحلیل تکنیکال XAU/USD · MarketAPI</span></div>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown("## تنظیمات")
    signal_mode = st.selectbox("سبک سیگنال", ["معمولی", "اسکالپ"], index=0)
    st.caption("منبع اصلی قیمت، کندل، اندیکاتورها و سیگنال‌ها: MarketAPI")
    alerts_enabled = st.toggle("اعلان رسیدن به اعداد طلایی", value=True)
    alert_tolerance = st.number_input(
        "فاصله هشدار (دلار)", min_value=0.10, max_value=5.00,
        value=0.50, step=0.10, help="وقتی قیمت به این فاصله از سطح برسد، هشدار ثبت می‌شود."
    )
    if st.button("تازه‌سازی دستی"):
        st.cache_data.clear()
        st.rerun()

tf_options = ["۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه"] if signal_mode == "اسکالپ" else ["۵ دقیقه", "۱۵ دقیقه", "۱ ساعت", "۴ ساعت", "روزانه"]
default_tf_index = 1 if signal_mode == "اسکالپ" else 0
st.markdown("### 📊 نمودار و تحلیل اصلی MarketAPI")
tf_label = st.selectbox(
    "تایم‌فریم نمودار (هم‌زمان برای تمام محاسبات و سیگنال‌ها)",
    tf_options,
    index=default_tf_index,
    key="marketapi_main_timeframe",
)
st.caption("با تغییر این گزینه، کندل‌ها، اندیکاتورها، سطوح حمایت/مقاومت و سیگنال‌ها همگی از همان تایم‌فریم MarketAPI دوباره محاسبه می‌شوند.")

# Refresh UI every 60 seconds; quote and candle requests use their own cache TTL.
st_autorefresh(interval=60_000, key="market_refresh")
key = api_key()

if not key:
    st.warning(
        "کلید API هنوز تنظیم نشده است. کلید را در Streamlit Secrets "
        "با نام MARKETAPI_KEY ذخیره کنید."
    )
    st.markdown("[ورود به MarketAPI و ساخت کلید رایگان](https://app.marketapi.app/)")
    st.stop()

tf, days = TFS[tf_label]
try:
    with st.spinner("دریافت قیمت و کندل‌های طلا..."):
        quote = quote_data(key)
        raw = candles_data(key, tf, days)
        if len(raw) < 55:
            raise ValueError("برای تحلیل، حداقل ۵۵ کندل لازم است.")
        df, signal = analyse(raw, scalp=(signal_mode == "اسکالپ"), current_price=quote["price"])
except Exception as error:
    st.error(f"خطا در دریافت داده MarketAPI: {error}")
    st.info(
        "در صورت خطای دسترسی، مجوزهای read:latest و read:ohlcv "
        "و نماد XAUUSD را در تنظیمات API بررسی کنید."
    )
    st.stop()

quote_time = pd.to_datetime(quote["time"], utc=True, errors="coerce")
quote_age = (
    (datetime.now(timezone.utc) - quote_time.to_pydatetime()).total_seconds()
    if not pd.isna(quote_time)
    else 999999
)
if quote_age < 0:
    quote_age = 999999

candle_age = (datetime.now(timezone.utc) - df.index[-1].to_pydatetime()).total_seconds()
if candle_age < 0:
    candle_age = 999999
age_limits = {
    "M1": 240,
    "M5": 1200,
    "M15": 3600,
    "H1": 21600,
    "H4": 64800,
    "D1": 172800,
}
market_closed = quote["status"] == "MARKET_CLOSED"
stale = (
    quote["status"] not in ("LIVE", "MARKET_CLOSED")
    or quote_age > 600
    or candle_age > (
        max(age_limits[tf], 72 * 3600) if market_closed else age_limits[tf]
    )
)

price = quote["price"]
support_levels, resistance_levels = detect_golden_levels(df, price)
limit_setups = build_limit_setups(df, support_levels, resistance_levels, price)
candle_close = float(df.Close.iloc[-1])
gap = abs(price - candle_close) / candle_close * 100 if candle_close else 999
gap_limits = {
    "M1": 0.15,
    "M5": 0.20,
    "M15": 0.35,
    "H1": 0.65,
    "H4": 1.20,
    "D1": 2.00,
}
atr_pct = (
    float(df["ATR"].iloc[-1]) / candle_close * 100
    if candle_close and pd.notna(df["ATR"].iloc[-1])
    else 0.0
)
gap_limit = max(gap_limits[tf], atr_pct * 2.5)
if gap > gap_limit:
    stale = True

# Suppress all actionable signals whenever the quote/candles are stale,
# unvalidated, or materially inconsistent.
if stale:
    signal = {
        **signal,
        "side": "WAIT",
        "confidence": 0,
        "entry": float(price),
        "sl": None,
        "tps": [],
        "trend": "نامشخص — داده نامعتبر",
    }

# Track limit ideas in this Streamlit session; suggestions never submit broker orders.
# Similar entries on repeated refreshes are merged instead of creating duplicates.
if "limit_order_states" not in st.session_state:
    st.session_state.limit_order_states = {}
limit_events = []
now_limit = datetime.now(timezone.utc)
limit_states = st.session_state.limit_order_states

# Retire pending suggestions from older rule versions; preserve active tracking.
for old_state in limit_states.values():
    if old_state.get("status") == "در انتظار" and old_state.get("rule_version") != LIMIT_RULE_VERSION:
        old_state["status"] = "جایگزین‌شده"
        old_state["closed_at"] = now_limit.isoformat()

# Keep a bounded history so the dashboard does not accumulate stale records forever.
for old_key, old_state in list(limit_states.items()):
    try:
        created = datetime.fromisoformat(old_state["created_at"])
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if (now_limit - created).total_seconds() > 7 * 86400:
            del limit_states[old_key]
    except (KeyError, TypeError, ValueError):
        del limit_states[old_key]

# Retain at most one pending idea per side and timeframe. Existing active
# ideas are tracked separately and are never silently replaced.
# Clean up duplicates left by older versions of the dashboard.
seen_pending = set()
for key, state in sorted(list(limit_states.items()),
                         key=lambda pair: pair[1].get("created_at", ""), reverse=True):
    if state.get("status") != "در انتظار":
        continue
    group = (state.get("timeframe"), state.get("side"))
    if group in seen_pending:
        state["status"] = "جایگزین‌شده"
        state["closed_at"] = now_limit.isoformat()
    else:
        seen_pending.add(group)

if not stale and not market_closed:
    atr_now = float(df["ATR"].iloc[-1])
    for setup in limit_setups:
        group = (tf, setup["side"])
        # Do not stack pending orders or create a new idea while one is active.
        if any((s.get("timeframe"), s.get("side")) == group
               and s.get("status") in ("در انتظار", "فعال‌شده")
               for s in limit_states.values()):
            continue
        spacing = max(LIMIT_MIN_PAIR_SPACING, LIMIT_PAIR_ATR * atr_now)
        if any(s.get("timeframe") == tf
               and s.get("status") in ("در انتظار", "فعال‌شده")
               and abs(float(s["entry"]) - setup["entry"]) < spacing
               for s in limit_states.values()):
            continue
        setup_key = f"{tf}|{setup['side']}|{now_limit.isoformat()}"
        limit_states[setup_key] = {
            **setup, "timeframe": tf, "status": "در انتظار",
            "created_at": now_limit.isoformat(), "event_flags": [],
        }
        limit_events.append(f"{setup['side']} جدید در {money(setup['entry'])}")

# Lifecycle monitoring applies to every pending or filled setup, not only today's candidates.
for state in limit_states.values():
    status = state.get("status")
    try:
        created = datetime.fromisoformat(state["created_at"])
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
    except (KeyError, TypeError, ValueError):
        continue
    age_hours = (now_limit - created).total_seconds() / 3600
    side = state.get("side")
    # Never change a pending/active setup using an old or inconsistent quote.
    # This avoids false fills, expiries and stop/target events during data outages.
    if stale or market_closed:
        continue

    if status == "در انتظار":
        touched = price <= state["entry"] if side == "BUY LIMIT" else price >= state["entry"]
        invalid = price <= state["sl"] if side == "BUY LIMIT" else price >= state["sl"]
        if age_hours >= 24:
            state["status"] = "منقضی"
            limit_events.append(f"{side} منقضی شد")
        elif invalid:
            state["status"] = "باطل‌شده"
            limit_events.append(f"{side} باطل شد؛ حد ضرر پیش از ورود لمس شد")
        elif touched:
            state["status"] = "فعال‌شده"
            state["filled_at"] = now_limit.isoformat()
            limit_events.append(f"{side} فعال شد؛ قیمت ورود {money(state['entry'])}")
    elif status == "فعال‌شده":
        stop_hit = price <= state["sl"] if side == "BUY LIMIT" else price >= state["sl"]
        target_hits = [
            i for i, target in enumerate(state.get("tps", []), 1)
            if (price >= target if side == "BUY LIMIT" else price <= target)
        ]
        if stop_hit:
            # Conservative handling when a polling interval may have crossed
            # both a target and stop: record the stop rather than assume a win.
            state["status"] = "حد ضرر"
            state["closed_at"] = now_limit.isoformat()
            limit_events.append(f"{side} · حد ضرر فعال شد ({money(state['sl'])})")
        elif target_hits:
            previous_hits = set(state.get("hit_tps", []))
            all_hits = sorted(previous_hits.union(target_hits))
            state["hit_tps"] = all_hits
            for target_no in target_hits:
                flag = f"TP{target_no}"
                if flag not in state.setdefault("event_flags", []):
                    state["event_flags"].append(flag)
                    limit_events.append(f"{side} · هدف TP{target_no} فعال شد")
            if len(all_hits) >= len(state.get("tps", [])) and state.get("tps"):
                state["status"] = "تکمیل‌شده"
                state["closed_at"] = now_limit.isoformat()
                limit_events.append(f"{side} · هر سه هدف سود محقق شد")

# Hard cap for session memory while retaining recent completed/cancelled history.
if len(limit_states) > 60:
    ordered = sorted(limit_states.items(), key=lambda pair: pair[1].get("created_at", ""))
    for old_key, _ in ordered[:len(limit_states) - 60]:
        del limit_states[old_key]

# Signal lifecycle alerts: activation, stop-loss hit, and each take-profit hit.
# State is kept per Streamlit session and each event is recorded only once.
if "trade_alert_history" not in st.session_state:
    st.session_state.trade_alert_history = []
if "tracked_signal" not in st.session_state:
    st.session_state.tracked_signal = None

trade_events = []
now_trade = datetime.now(timezone.utc)
valid_trade_signal = (not stale) and signal["side"] in ("BUY", "SELL")
tracked = st.session_state.tracked_signal
base_signal_key = f"{signal_mode}|{tf}|{signal['side']}" if valid_trade_signal else None
if valid_trade_signal:
    if tracked is not None and tracked.get("base_key") == base_signal_key and not tracked.get("closed"):
        signal_key = tracked["key"]
    else:
        signal_key = f"{base_signal_key}|{df.index[-1].isoformat()}"
else:
    signal_key = None

if valid_trade_signal and (tracked is None or tracked.get("key") != signal_key):
    tracked = {
        "key": signal_key,
        "base_key": base_signal_key,
        "side": signal["side"],
        "entry": float(signal["entry"]),
        "sl": float(signal["sl"]),
        "tps": [float(value) for value in signal["tps"]],
        "hit_tps": [],
        "closed": False,
        "activated_at": now_trade.isoformat(),
    }
    st.session_state.tracked_signal = tracked
    trade_events.append({
        "kind": "activation",
        "title": "سیگنال فعال شد",
        "detail": f"{tracked['side']} · ورود {money(tracked['entry'])} · حدضرر {money(tracked['sl'])}",
        "price": float(price),
        "time": now_trade.strftime("%H:%M:%S UTC"),
    })

elif tracked is not None and not tracked.get("closed") and not stale:
    side = tracked["side"]
    stop_hit = price <= tracked["sl"] if side == "BUY" else price >= tracked["sl"]
    if stop_hit:
        tracked["closed"] = True
        trade_events.append({
            "kind": "stop",
            "title": "حد ضرر فعال شد",
            "detail": f"{side} · حدضرر {money(tracked['sl'])}",
            "price": float(price),
            "time": now_trade.strftime("%H:%M:%S UTC"),
        })
    else:
        for index, target in enumerate(tracked["tps"], start=1):
            if index in tracked["hit_tps"]:
                continue
            target_hit = price >= target if side == "BUY" else price <= target
            if target_hit:
                tracked["hit_tps"].append(index)
                trade_events.append({
                    "kind": "target",
                    "title": f"حد سود TP{index} فعال شد",
                    "detail": f"{side} · هدف {money(target)}",
                    "price": float(price),
                    "time": now_trade.strftime("%H:%M:%S UTC"),
                })
        if len(tracked["hit_tps"]) == len(tracked["tps"]):
            tracked["closed"] = True
    st.session_state.tracked_signal = tracked

for event in trade_events:
    st.session_state.trade_alert_history.insert(0, event)
    st.toast(
        f"{event['title']} | {event['detail']} | قیمت فعلی {money(event['price'])}",
        icon="🔔",
    )
st.session_state.trade_alert_history = st.session_state.trade_alert_history[:20]

# Alerts are grouped by price level so one market touch creates one notification,
# even when the same level is both a psychological number and support/resistance.
if "gold_alert_history" not in st.session_state:
    st.session_state.gold_alert_history = []
if "gold_alert_last_sent" not in st.session_state:
    st.session_state.gold_alert_last_sent = {}

previous_price = st.session_state.get("gold_alert_previous_price")
new_alerts = []

if alerts_enabled and not stale:
    candidates = []
    rounded_base = round(price / 5.0) * 5.0
    for offset in range(-12, 13):
        candidates.append((rounded_base + offset * 5.0, "عدد طلایی"))
    candidates.extend((item["price"], "حمایت") for item in support_levels)
    candidates.extend((item["price"], "مقاومت") for item in resistance_levels)

    # Merge overlapping candidate levels before checking for a touch.
    candidates.sort(key=lambda item: item[0])
    grouped = []
    merge_distance = max(0.05, min(alert_tolerance, 0.50))
    for level_price, level_type in candidates:
        if grouped and abs(level_price - grouped[-1]["level"]) <= merge_distance:
            group = grouped[-1]
            group["types"].add(level_type)
            group["levels"].append(float(level_price))
            group["level"] = sum(group["levels"]) / len(group["levels"])
        else:
            grouped.append({"level": float(level_price), "levels": [float(level_price)], "types": {level_type}})

    now_utc = datetime.now(timezone.utc)
    for group in grouped:
        level_price = sum(group["levels"]) / len(group["levels"])
        distance_hit = abs(price - level_price) <= alert_tolerance
        crossed_level = (
            previous_price is not None
            and min(previous_price, price) <= level_price <= max(previous_price, price)
            and abs(previous_price - price) > 0
        )
        if not (distance_hit or crossed_level):
            continue

        # Cooldown is keyed only by price, not by alert category, to avoid duplicates.
        alert_key = f"{level_price:.2f}"
        last_sent = st.session_state.gold_alert_last_sent.get(alert_key)
        if last_sent and (now_utc - last_sent).total_seconds() < 600:
            continue

        ordered_types = [label for label in ("عدد طلایی", "حمایت", "مقاومت") if label in group["types"]]
        alert = {
            "type": " + ".join(ordered_types),
            "level": float(level_price),
            "price": float(price),
            "time": now_utc.strftime("%H:%M:%S UTC"),
        }
        new_alerts.append(alert)
        st.session_state.gold_alert_last_sent[alert_key] = now_utc

st.session_state.gold_alert_previous_price = float(price)
for alert in new_alerts:
    st.session_state.gold_alert_history.insert(0, alert)
    st.session_state.gold_alert_history = st.session_state.gold_alert_history[:10]
    st.toast(
        f"🔔 برخورد قیمت با {alert['type']} در {money(alert['level'])} | قیمت فعلی: {money(alert['price'])}",
        icon="🔔",
    )

# Quote values are deliberately split into independent cards. This avoids
# bid/ask digits colliding in RTL layouts and makes each value readable on phones.
price_col, bid_col, ask_col, status_col = st.columns(4)
price_col.metric("قیمت MarketAPI", money(price))
bid_col.metric("قیمت Bid", money(quote["bid"]))
ask_col.metric("قیمت Ask", money(quote["ask"]))
status_col.metric(
    "وضعیت",
    "بازار بسته" if market_closed else ("زنده" if not stale else "قدیمی/نامعتبر"),
)

st.caption(
    f"وضعیت خام MarketAPI: {quote['status']} · حد مجاز اختلاف: {gap_limit:.2f}% · "
    f"زمان قیمت: {quote['time'] or 'نامشخص'} UTC · "
    f"سن قیمت: {int(quote_age) if quote_age < 999999 else 'نامشخص'} ثانیه · "
    f"آخرین کندل: {df.index[-1].strftime('%Y-%m-%d %H:%M UTC')} · "
    f"اختلاف قیمت و کندل: {gap:.2f}%"
)

left, right = st.columns([1, 2])
with left:
    st.markdown('<div class="panel"><b>امتیاز تطابق شرایط</b>', unsafe_allow_html=True)
    st.progress(signal["confidence"] / 100)
    st.markdown(
        f'<b style="font-size:23px;color:#00d7a4">{signal["confidence"]}%</b><br>'
        f'<b>روند: {signal["trend"]}</b><br>'
        f'<span class="muted">RSI {signal["rsi"]:.1f} · '
        f'EMA20 {money(signal["ema20"])} · EMA50 {money(signal["ema50"])}</span></div>',
        unsafe_allow_html=True,
    )

with right:
    signal_label = {
        "BUY": "🟢 BUY / خرید",
        "SELL": "🔴 SELL / فروش",
        "WAIT": "🟡 WAIT / انتظار",
    }[signal["side"]]
    st.markdown(
        f'<div class="signal"><b style="font-size:21px">{signal_label}</b><br>'
        f'<span class="muted">{signal_mode} · EMA · RSI · MACD · ATR · {tf_label}</span></div>',
        unsafe_allow_html=True,
    )

    if stale:
        st.error("داده قدیمی، تأییدنشده یا ناسازگار است؛ سیگنال به WAIT تغییر کرد و تمام سطوح ورود و خروج غیرفعال شدند.")
    elif signal["side"] == "WAIT":
        st.info("شرایط ورود کامل نیست.")
    else:
        st.success(
            "داده قابل قبول است؛ اسپرد MetaGold را پیش از معامله بررسی کنید."
        )

    level_columns = st.columns(5)
    levels = [
        ("ورود", signal["entry"]),
        ("حدضرر", signal["sl"]),
        ("TP1", signal["tps"][0] if signal["tps"] else None),
        ("TP2", signal["tps"][1] if signal["tps"] else None),
        ("TP3", signal["tps"][2] if signal["tps"] else None),
    ]
    for column, (name, value) in zip(level_columns, levels):
        column.metric(
            name,
            money(value) if not stale and signal["side"] != "WAIT" else "—",
        )



st.markdown("### 🔔 اعلان‌های سیگنال، حد ضرر و حد سود")
if trade_events:
    for event in trade_events:
        if event["kind"] == "stop":
            st.error(f"**{event['title']}** · {event['detail']} · قیمت: {money(event['price'])} · {event['time']}")
        elif event["kind"] == "target":
            st.success(f"**{event['title']}** · {event['detail']} · قیمت: {money(event['price'])} · {event['time']}")
        else:
            st.info(f"**{event['title']}** · {event['detail']} · قیمت: {money(event['price'])} · {event['time']}")
elif st.session_state.trade_alert_history:
    with st.expander("تاریخچه اعلان‌های معاملاتی", expanded=False):
        for event in st.session_state.trade_alert_history:
            st.write(f"🔔 {event['time']} · {event['title']} · {event['detail']} · قیمت {money(event['price'])}")
else:
    st.caption("با فعال شدن سیگنال معتبر، اعلان‌های ورود، حد ضرر و حد سود در این بخش ثبت می‌شوند.")

st.markdown("### 🎯 سیگنال‌های لیمیت (Pending Limit)")
if stale:
    st.warning("به‌دلیل قدیمی بودن داده، پیشنهادهای لیمیت و پایش آن‌ها متوقف است.")
else:
    if limit_events:
        for message in limit_events:
            st.info("🔔 " + message)
    visible_limit_states = sorted(
        (item for item in st.session_state.limit_order_states.values()
         if item.get("timeframe") == tf and item.get("status") in ("در انتظار", "فعال‌شده")),
        key=lambda item: item.get("created_at", ""), reverse=True
    )
    if visible_limit_states:
        for item in visible_limit_states:
            color = "🟢" if item["side"] == "BUY LIMIT" else "🔴"
            hit_text = " · اهداف لمس‌شده: " + ", ".join(f"TP{x}" for x in item.get("hit_tps", [])) if item.get("hit_tps") else ""
            st.markdown(
                f"**{color} {item['side']} — {item['status']}** · ناحیه {item['zone']} · قدرت {item['strength']}٪  "
                f"\nورود: **{money(item['entry'])}** · حدضرر: **{money(item['sl'])}**{hit_text}  "
                f"\nTP1: **{money(item['tps'][0])}** · TP2: **{money(item['tps'][1])}** · TP3: **{money(item['tps'][2])}**"
            )
    else:
        st.caption("در فاصله مناسب قیمت، سطح معتبر برای سفارش لیمیت پیدا نشد.")
    st.caption("برای هر جهت و تایم‌فریم فقط یک پیشنهاد در انتظار نگهداری می‌شود؛ فاصله ورود از قیمت حداقل ۱٫۲۵ ATR یا ۲ دلار است؛ فاصله دو ورود حداقل ۲٫۵ ATR یا ۵ دلار است (هرکدام بزرگ‌تر باشد). اهداف لیمیت ۲، ۲٫۵ و ۳ برابر ریسک هستند. پیشنهادها پس از ۲۴ ساعت منقضی می‌شوند. پایش فقط با داده معتبر MarketAPI انجام می‌شود. فعال‌شدن یعنی قیمت به سطح ورود رسیده است؛ سفارش واقعی در بروکر ثبت نمی‌شود.")

st.markdown("### اعداد طلایی حمایت و مقاومت")
level_left, level_right = st.columns(2)
with level_left:
    st.markdown("**🟢 حمایت‌های نزدیک**")
    if support_levels:
        for item in support_levels:
            tag = "⭐ عدد رُند" if item["golden"] else "ناحیه تکنیکال"
            st.write(f"**{money(item['price'])}**  · {tag} · قدرت تقریبی {item['strength']}٪")
    else:
        st.caption("حمایت معتبر نزدیک پیدا نشد.")
with level_right:
    st.markdown("**🔴 مقاومت‌های نزدیک**")
    if resistance_levels:
        for item in resistance_levels:
            tag = "⭐ عدد رُند" if item["golden"] else "ناحیه تکنیکال"
            st.write(f"**{money(item['price'])}**  · {tag} · قدرت تقریبی {item['strength']}٪")
    else:
        st.caption("مقاومت معتبر نزدیک پیدا نشد.")
st.caption("اعداد طلایی از مضارب ۵ دلاری طلا و نواحی برخورد سقف/کف کندل‌ها استخراج می‌شوند؛ قدرت، امتیاز الگوریتمی است و تضمین واکنش قیمت نیست.")

st.markdown("### 🔔 اعلان‌های رسیدن قیمت")
if not alerts_enabled:
    st.info("اعلان‌ها غیرفعال هستند. از تنظیمات سمت راست/منوی کناری فعالشان کنید.")
elif stale:
    st.warning("به‌دلیل قدیمی یا نامعتبر بودن داده، اعلان برخورد فعلاً غیرفعال است.")
elif new_alerts:
    for alert in new_alerts:
        st.success(
            f"🔔 برخورد تشخیص داده شد: **{alert['type']} {money(alert['level'])}** · "
            f"قیمت ثبت‌شده: **{money(alert['price'])}** · {alert['time']}"
        )
else:
    st.caption(f"اعلان هوشمند فعال است؛ سطوح هم‌قیمت (مثلاً حمایت و عدد طلایی) در یک هشدار ادغام می‌شوند. فاصله هشدار: {alert_tolerance:.2f} دلار.")

if st.session_state.gold_alert_history:
    with st.expander("تاریخچه آخرین اعلان‌ها", expanded=False):
        for alert in st.session_state.gold_alert_history:
            st.write(
                f"🔔 {alert['time']} · {alert['type']} {money(alert['level'])} · "
                f"قیمت هنگام هشدار: {money(alert['price'])}"
            )

st.markdown("### 📈 نمودار کندلی اصلی XAU/USD — MarketAPI")

# محاسبات اندیکاتورها روی کل داده انجام می‌شود؛ فقط تعداد کندل‌های
# قابل مشاهده محدود می‌شود تا نمودار در صفحه موبایل خواناتر باشد.
visible_bars = {"M1": 120, "M5": 100, "M15": 100, "H1": 120, "H4": 120, "D1": 180}[tf]
chart_df = df.tail(visible_bars).copy()

figure = go.Figure()

figure.add_trace(
    go.Candlestick(
        x=chart_df.index,
        open=chart_df.Open,
        high=chart_df.High,
        low=chart_df.Low,
        close=chart_df.Close,
        name="XAU/USD · MarketAPI",
        increasing_line_color="#18c997",
        decreasing_line_color="#ff5b68",
        increasing_fillcolor="#18c997",
        decreasing_fillcolor="#ff5b68",
        whiskerwidth=0.45,
    )
)

if signal_mode == "اسکالپ":
    figure.add_trace(go.Scatter(x=chart_df.index, y=chart_df.EMA9, name="EMA9", line=dict(width=1.8, color="#f4a340")))
    figure.add_trace(go.Scatter(x=chart_df.index, y=chart_df.EMA21, name="EMA21", line=dict(width=1.8, color="#25c6b3")))
else:
    figure.add_trace(go.Scatter(x=chart_df.index, y=chart_df.EMA20, name="EMA20", line=dict(width=1.8, color="#f4a340")))
    figure.add_trace(go.Scatter(x=chart_df.index, y=chart_df.EMA50, name="EMA50", line=dict(width=1.8, color="#25c6b3")))

# Support/resistance and pending levels are drawn without in-chart text labels.
# This prevents labels from stacking on top of each other on narrow mobile screens.
for item in support_levels:
    figure.add_hline(
        y=item["price"], line_dash="dot", line_color="#18c997",
        line_width=1.2, opacity=0.78,
    )
for item in resistance_levels:
    figure.add_hline(
        y=item["price"], line_dash="dot", line_color="#ff6b75",
        line_width=1.2, opacity=0.78,
    )

if not stale:
    for setup in limit_setups:
        figure.add_hline(
            y=setup["entry"], line_dash="dash",
            line_color="#7dd3fc" if setup["side"] == "BUY LIMIT" else "#f0abfc",
            line_width=1.8, opacity=0.9,
        )

if not stale and signal["side"] in ("BUY", "SELL"):
    is_buy = signal["side"] == "BUY"
    marker_y = (
        float(chart_df.Low.iloc[-1]) * 0.9995
        if is_buy
        else float(chart_df.High.iloc[-1]) * 1.0005
    )

    figure.add_trace(
        go.Scatter(
            x=[chart_df.index[-1]],
            y=[marker_y],
            mode="markers",
            name="محل سیگنال",
            marker=dict(
                symbol="triangle-up" if is_buy else "triangle-down",
                size=15,
                color="#18c997" if is_buy else "#ff5b68",
                line=dict(width=1, color="#ffffff"),
            ),
            hovertemplate="محل سیگنال: %{y:.2f}<extra></extra>",
        )
    )

    chart_levels = [
        ("ENTRY", signal["entry"], "#f6c344", "dash"),
        ("SL", signal["sl"], "#ff5b68", "dash"),
        ("TP1", signal["tps"][0], "#18c997", "dot"),
        ("TP2", signal["tps"][1], "#18c997", "dot"),
        ("TP3", signal["tps"][2], "#18c997", "dot"),
    ]

    for name, value, color, dash in chart_levels:
        figure.add_hline(
            y=value,
            line_dash=dash,
            line_color=color,
            line_width=1.5,
            opacity=0.95,
            annotation_text=None,
        )

else:
    st.caption("سیگنال فعال نیست یا داده معتبر نیست؛ خطوط معاملاتی سیگنال نمایش داده نمی‌شوند.")

figure.update_layout(
    template="plotly_dark",
    height=520,
    autosize=True,
    margin=dict(l=42, r=12, t=42, b=42),
    paper_bgcolor="#071321",
    plot_bgcolor="#071321",
    xaxis_rangeslider_visible=False,
    legend=dict(
        orientation="h",
        yanchor="bottom",
        y=1.02,
        xanchor="left",
        x=0,
        font=dict(size=10),
    ),
    font=dict(family="Vazirmatn", size=10, color="#dce8f7"),
    xaxis_title="زمان",
    yaxis_title="قیمت (دلار/اونس)",
    hovermode="x unified",
    dragmode="pan",
)

figure.update_xaxes(
    showgrid=True,
    gridcolor="#26394c",
    gridwidth=1,
    tickfont=dict(size=10),
    fixedrange=False,
    rangeslider_visible=False,
)

figure.update_yaxes(
    showgrid=True,
    gridcolor="#26394c",
    gridwidth=1,
    tickfont=dict(size=9),
    nticks=8,
    side="right",
    tickformat=",.2f",
    fixedrange=False,
    automargin=True,
)


st.plotly_chart(
    figure,
    use_container_width=True,
    config={
        "responsive": True,
        "displaylogo": False,
        "scrollZoom": True,
        "doubleClick": "reset",
        "modeBarButtonsToRemove": ["lasso2d", "select2d"],
    },
)
st.caption(
    f"منبع مستقیم تمام کندل‌های این نمودار: MarketAPI · نماد XAUUSD · تایم‌فریم: {tf} · "
    "سیگنال و سطوح ورود/حدضرر/اهداف از همین داده‌ها محاسبه شده‌اند؛ این نمودار نتیجه بک‌تست نیست."
)

# Keep exact prices in a readable area below the chart instead of overlaying labels.
if support_levels or resistance_levels:
    level_parts = []
    if support_levels:
        level_parts.append("حمایت: " + "، ".join(money(x["price"]) for x in support_levels[:4]))
    if resistance_levels:
        level_parts.append("مقاومت: " + "، ".join(money(x["price"]) for x in resistance_levels[:4]))
    st.caption(" | ".join(level_parts))
if not stale and limit_setups:
    st.caption("لیمیت‌ها: " + " | ".join(
        f"{x['side']} {money(x['entry'])}" for x in limit_setups[:4]
    ))
if not stale and signal["side"] in ("BUY", "SELL"):
    st.caption(
        "سطوح سیگنال — ورود: " + money(signal["entry"])
        + " | حدضرر: " + money(signal["sl"])
        + " | TP1: " + money(signal["tps"][0])
        + " | TP2: " + money(signal["tps"][1])
        + " | TP3: " + money(signal["tps"][2])
    )
st.markdown(
    '<div class="panel"><b>مدیریت ریسک</b><br>'
    '<span class="muted">این سامانه فقط تحلیل می‌کند و سفارش ثبت نمی‌کند. '
    'قیمت MarketAPI ممکن است با قیمت اجرایی MetaGold متفاوت باشد. '
    'حدضرر و اهداف بر پایه ATR هستند و تضمین سود نیستند. '
    'ابتدا روی حساب دمو آزمایش کنید.</span></div>',
    unsafe_allow_html=True,
)

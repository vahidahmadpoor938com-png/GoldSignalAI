import os
from datetime import datetime, timezone
import requests
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go

st.set_page_config(page_title="GoldSignal AI | XAUUSD", page_icon="🥇", layout="wide", initial_sidebar_state="collapsed")

BASE = "https://xaus.com/api/v1"
TIMEFRAMES = {
    "۵ دقیقه": ("5m", "5m", "5d"),
    "۱۵ دقیقه": ("15m", "15m", "5d"),
    "۱ ساعت": ("1h", "1h", "3mo"),
    "۴ ساعت": ("4h", "1h", "3mo"),
    "روزانه": ("1d", "1d", "1y"),
}
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@300;400;500;600;700;800&display=swap');
html,body,[class*="css"]{font-family:'Vazirmatn',sans-serif;direction:rtl}
.stApp{background:radial-gradient(circle at 85% 0%,#14243a 0,#06111f 38%,#030914 100%);color:#edf3ff}
.block-container{max-width:1180px;padding-top:1.2rem;padding-bottom:2rem}
.hero{background:linear-gradient(110deg,#081321,#0d1d30 55%,#111b29);border:1px solid #253b50;border-radius:22px;padding:22px 24px;margin-bottom:16px;box-shadow:0 10px 35px #0005}
.gold{color:#ffbf26;font-weight:800}.panel{background:linear-gradient(145deg,#0b1c2b,#071321);border:1px solid #1b3d4a;border-radius:18px;padding:18px;margin:8px 0}
.signal{border:1px solid #00c995;border-radius:18px;background:linear-gradient(120deg,#062a2b,#0b1a2a);padding:18px;text-align:center}
.muted{color:#9eafc5;font-size:13px}div[data-testid="stMetric"]{background:#071522;border:1px solid #20384b;padding:12px;border-radius:14px}
.stButton>button{background:linear-gradient(90deg,#f6ae18,#ffd45b);color:#17120a;border:0;border-radius:12px;font-weight:800;min-height:44px;width:100%}
[data-testid="stSidebar"] *{direction:rtl;text-align:right}
[data-testid="stSidebar"] label{white-space:normal!important;overflow-wrap:anywhere}
@media(max-width:700px){.block-container{padding-left:1rem;padding-right:1rem}
 [data-testid="stHorizontalBlock"]{flex-wrap:wrap;gap:.5rem}
 [data-testid="stColumn"]{min-width:min(100%,145px)!important;flex:1 1 145px!important}
}
footer{visibility:hidden}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

def get_json(url, params=None, timeout=10):
    r = requests.get(url, params=params, timeout=timeout,
                     headers={"User-Agent": "GoldSignalAI/1.1"})
    r.raise_for_status()
    data = r.json()
    if not isinstance(data, dict):
        raise ValueError("پاسخ منبع قیمت معتبر نیست.")
    return data

@st.cache_data(ttl=45, show_spinner=False)
def get_spot():
    return get_json(f"{BASE}/spot", {"compact": "1"})

@st.cache_data(ttl=45, show_spinner=False)
def get_chart(interval, period):
    return get_json(f"{BASE}/chart", {
        "symbol": "xau", "range": period, "interval": interval
    })

def to_frame(payload):
    rows = payload.get("points", [])
    if not rows:
        raise ValueError("منبع اصلی کندل معتبری برنگرداند.")
    frame = pd.DataFrame(rows)
    required = {"t", "o", "h", "l", "c"}
    if not required.issubset(frame.columns):
        raise ValueError("ساختار کندل‌های دریافتی معتبر نیست.")
    frame["time"] = pd.to_datetime(frame["t"], unit="s", utc=True)
    for col in ["o", "h", "l", "c"]:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    frame = frame.dropna(subset=["o", "h", "l", "c"])
    frame = frame.sort_values("time").drop_duplicates("time")
    return frame.rename(columns={
        "o": "Open", "h": "High", "l": "Low", "c": "Close"
    }).set_index("time")[["Open", "High", "Low", "Close"]]

def indicators(df):
    x = df.copy()
    x["EMA20"] = x["Close"].ewm(span=20, adjust=False).mean()
    x["EMA50"] = x["Close"].ewm(span=50, adjust=False).mean()
    delta = x["Close"].diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    x["RSI"] = (100 - 100/(1+rs)).fillna(50)
    fast = x["Close"].ewm(span=12, adjust=False).mean()
    slow = x["Close"].ewm(span=26, adjust=False).mean()
    x["MACD"] = fast - slow
    x["MACD_SIGNAL"] = x["MACD"].ewm(span=9, adjust=False).mean()
    prev = x["Close"].shift(1)
    tr = pd.concat([
        x["High"]-x["Low"], (x["High"]-prev).abs(),
        (x["Low"]-prev).abs()
    ], axis=1).max(axis=1)
    x["ATR"] = tr.ewm(alpha=1/14, adjust=False).mean()
    return x

def make_signal(df):
    last = df.iloc[-1]
    bullish = sum([
        last["EMA20"] > last["EMA50"],
        last["Close"] > last["EMA20"],
        last["MACD"] > last["MACD_SIGNAL"],
        50 <= last["RSI"] <= 70
    ])
    bearish = sum([
        last["EMA20"] < last["EMA50"],
        last["Close"] < last["EMA20"],
        last["MACD"] < last["MACD_SIGNAL"],
        30 <= last["RSI"] <= 50
    ])
    side, score = (("BUY", bullish) if bullish >= 3 else
                   (("SELL", bearish) if bearish >= 3 else
                    ("WAIT", max(bullish, bearish))))
    entry = float(last["Close"])
    atr = max(float(last["ATR"]), entry * 0.0005)
    direction = 1 if side == "BUY" else (-1 if side == "SELL" else 0)
    sl = entry - direction * 1.5 * atr if direction else None
    targets = [entry + direction*r*atr for r in (1.5, 3, 4.5)] if direction else []
    return {
        "side": side, "confidence": int(score*25), "entry": entry,
        "sl": sl, "targets": targets, "rsi": float(last["RSI"]),
        "atr": atr,
        "trend": "صعودی" if last["EMA20"] > last["EMA50"] else "نزولی",
        "ema20": float(last["EMA20"]), "ema50": float(last["EMA50"])
    }

def fmt(value):
    return f"{value:,.2f}" if value is not None else "—"

def get_twelvedata(interval):
    key = os.getenv("TWELVEDATA_API_KEY", "")
    try:
        key = key or st.secrets.get("TWELVEDATA_API_KEY", "")
    except Exception:
        pass
    if not key:
        return None, "کلید Twelve Data تنظیم نشده است."
    aliases = {"5m": "5min", "15m": "15min", "1h": "1h", "1d": "1day"}
    data = get_json("https://api.twelvedata.com/time_series", {
        "symbol": "XAU/USD", "interval": aliases.get(interval, "1h"),
        "outputsize": 300, "apikey": key, "format": "JSON"
    })
    if data.get("status") == "error" or "values" not in data:
        return None, data.get("message", "داده‌ای دریافت نشد.")
    df = pd.DataFrame(data["values"])
    df["time"] = pd.to_datetime(df["datetime"], utc=True)
    for col in ["open", "high", "low", "close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna().sort_values("time").set_index("time")
    return df.rename(columns={
        "open": "Open", "high": "High", "low": "Low", "close": "Close"
    })[["Open", "High", "Low", "Close"]], None

st.markdown("""
<div class="hero"><div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
<div><div style="font-size:27px;font-weight:800">سیگنال هوشمند <span class="gold">طلا</span></div>
<div class="muted">سامانه تحلیل تکنیکال XAU/USD</div></div>
<div style="text-align:left"><div class="gold" style="font-size:30px">XAUUSD</div>
<div class="muted">Gold Spot</div></div></div></div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("## ⚙️ تنظیمات تحلیل")
    selected = st.selectbox("تایم‌فریم", list(TIMEFRAMES.keys()), index=0)
    st.caption("منبع اصلی: XAUS · منبع دوم اختیاری: Twelve Data")
    st.caption("برای منبع دوم، TWELVEDATA_API_KEY را در Secrets تنظیم کنید.")
    if st.button("🔄 تازه‌سازی داده‌ها"):
        st.cache_data.clear()
        st.rerun()

interval, chart_interval, period = TIMEFRAMES[selected]
try:
    with st.spinner("در حال دریافت داده‌های بازار..."):
        spot = get_spot()
        payload = get_chart(chart_interval, period)
        candles = to_frame(payload)
        if interval == "4h":
            candles = candles.resample("4h").agg({
                "Open": "first", "High": "max", "Low": "min", "Close": "last"
            }).dropna()
        if len(candles) < 55:
            raise ValueError("تعداد کندل‌ها برای محاسبه شاخص‌ها کافی نیست.")
        candles = indicators(candles)

    state = spot.get("data_state", {}) or {}
    spot_price = float(spot.get("spot_usd_oz") or 0)
    age_raw = state.get("age_seconds")
    age = int(age_raw) if age_raw is not None else None
    now = datetime.now(timezone.utc)
    candle_age = max(0, (now-candles.index[-1].to_pydatetime()).total_seconds())

    # آخر هفته بازار نقدی طلا ممکن است بسته باشد؛ کهنگی کندل جمعه را جداگانه می‌سنجیم.
    weekend_closed = now.weekday() == 5 or (now.weekday() == 6 and now.hour < 22)
    if interval in ("5m", "15m"):
        freshness_limit = 1200
    elif interval == "1h":
        freshness_limit = 6 * 3600
    elif interval == "4h":
        freshness_limit = 18 * 3600
    else:
        freshness_limit = 48 * 3600
    candle_limit = max(freshness_limit, 72 * 3600) if weekend_closed else freshness_limit

    stale = state.get("status") not in ("fresh", None)
    if age is not None and age > 600:
        stale = True
    if candle_age > candle_limit:
        stale = True
    if spot_price <= 0:
        stale = True

    candle_close = float(candles["Close"].iloc[-1])
    price_gap_pct = (abs(spot_price-candle_close)/candle_close*100
                     if spot_price > 0 and candle_close > 0 else 999)
    # اختلاف بیش از 1.2 درصد به عنوان ناسازگاری منبع علامت‌گذاری می‌شود.
    if price_gap_pct > 1.2:
        stale = True
    signal = make_signal(candles)
except Exception as exc:
    st.error(f"دریافت یا پردازش داده بازار ناموفق بود: {exc}")
    st.warning("تا زمان دریافت داده معتبر، سیگنال معاملاتی نمایش داده نمی‌شود.")
    st.stop()

p1, p2, p3 = st.columns(3)
p1.metric("قیمت مرجع XAUS (دلار/اونس)", fmt(spot_price))
p2.metric("آخرین بسته‌شدن کندل", fmt(candle_close))
p3.metric("وضعیت داده", "تازه" if not stale else "قدیمی / نامعتبر")
age_label = f"{age} ثانیه" if age is not None else "نامشخص"
st.caption(
    f"زمان مرجع: {spot.get('price_as_of', spot.get('updated_at', 'نامشخص'))}"
    f" · سن داده: {age_label}"
    f" · آخرین کندل: {candles.index[-1].strftime('%Y-%m-%d %H:%M UTC')}"
    f" · اختلاف قیمت spot و کندل: {price_gap_pct:.2f}%"
)

left, right = st.columns([1, 2])
with left:
    st.markdown('<div class="panel">', unsafe_allow_html=True)
    st.markdown("### قدرت سیگنال")
    st.progress(signal["confidence"]/100)
    st.markdown(
        f"<div style='font-size:30px;font-weight:800;color:#00d7a4'>{signal['confidence']}%</div>",
        unsafe_allow_html=True
    )
    st.markdown("### روند بازار")
    st.markdown(
        f"<div style='font-size:23px;color:#00d7a4;font-weight:700'>{signal['trend']}</div>",
        unsafe_allow_html=True
    )
    st.markdown(
        f"<div class='muted'>RSI: {signal['rsi']:.1f} · "
        f"EMA20: {fmt(signal['ema20'])} · EMA50: {fmt(signal['ema50'])}</div>",
        unsafe_allow_html=True
    )
    st.markdown("</div>", unsafe_allow_html=True)

with right:
    label = {
        "BUY": "🟢 BUY / خرید",
        "SELL": "🔴 SELL / فروش",
        "WAIT": "🟡 WAIT / در انتظار"
    }[signal["side"]]
    st.markdown(
        f"<div class='signal'><div style='font-size:25px;font-weight:800'>{label}</div>"
        f"<div class='muted'>تحلیل EMA، RSI، MACD و ATR · {selected}</div></div>",
        unsafe_allow_html=True
    )
    if stale:
        st.error("داده قدیمی یا قیمت منابع ناسازگار است؛ سطوح ورود، حدضرر و حدسود غیرفعال‌اند.")
    elif signal["side"] == "WAIT":
        st.info("شرایط ورود کامل نیست؛ منتظر تأیید بیشتر بمانید.")
    else:
        st.success("داده از نظر زمانی و اختلاف قیمت قابل قبول است؛ اسپرد بروکر را جداگانه بررسی کنید.")
    cols = st.columns(5)
    vals = [
        ("ورود", signal["entry"]),
        ("حد ضرر", signal["sl"]),
        ("TP1", signal["targets"][0] if signal["targets"] else None),
        ("TP2", signal["targets"][1] if signal["targets"] else None),
        ("TP3", signal["targets"][2] if signal["targets"] else None)
    ]
    for col, (name, val) in zip(cols, vals):
        show = not stale and signal["side"] != "WAIT"
        col.metric(name, fmt(val) if show else "—")

st.markdown("### 📊 نمودار اختصاصی XAU/USD همراه سیگنال")
fig = go.Figure()
fig.add_trace(go.Candlestick(
    x=candles.index,
    open=candles["Open"], high=candles["High"],
    low=candles["Low"], close=candles["Close"],
    name="XAU/USD"
))
fig.add_trace(go.Scatter(
    x=candles.index, y=candles["EMA20"],
    name="EMA 20", line=dict(width=1.4)
))
fig.add_trace(go.Scatter(
    x=candles.index, y=candles["EMA50"],
    name="EMA 50", line=dict(width=1.4)
))

# Place the latest confirmed signal marker on the most recent candle.
last_time = candles.index[-1]
last_low = float(candles["Low"].iloc[-1])
last_high = float(candles["High"].iloc[-1])
signal_is_actionable = (not stale and signal["side"] in ("BUY", "SELL"))

if signal_is_actionable:
    is_buy = signal["side"] == "BUY"
    marker_y = last_low * 0.999 if is_buy else last_high * 1.001
    fig.add_trace(go.Scatter(
        x=[last_time], y=[marker_y],
        mode="markers+text",
        name="سیگنال",
        text=["BUY / خرید" if is_buy else "SELL / فروش"],
        textposition="bottom center" if is_buy else "top center",
        marker=dict(
            symbol="triangle-up" if is_buy else "triangle-down",
            size=16,
            color="#00d7a4" if is_buy else "#ff5364",
            line=dict(width=1, color="#ffffff")
        ),
        textfont=dict(size=12, color="#ffffff"),
        hovertemplate="%{text}<br>زمان: %{x}<br>سطح: %{y:.2f}<extra></extra>"
    ))
    levels = [
        ("ENTRY", signal["entry"], "#f6c344", "dash"),
        ("SL", signal["sl"], "#ff5364", "dash"),
        ("TP1", signal["targets"][0], "#00d7a4", "dot"),
        ("TP2", signal["targets"][1], "#00d7a4", "dot"),
        ("TP3", signal["targets"][2], "#00d7a4", "dot"),
    ]
    for level_name, level_value, level_color, dash in levels:
        fig.add_hline(
            y=level_value, line_dash=dash, line_color=level_color,
            annotation_text=f"{level_name} {level_value:.2f}",
            annotation_position="right"
        )
else:
    fig.add_annotation(
        text="سیگنال فعال نیست؛ داده قدیمی است یا شرایط ورود کامل نیست.",
        xref="paper", yref="paper", x=0.5, y=1.08,
        showarrow=False, font=dict(color="#f6c344", size=12)
    )

fig.update_layout(
    template="plotly_dark",
    height=500,
    margin=dict(l=8, r=55, t=42, b=8),
    paper_bgcolor="#071321",
    plot_bgcolor="#071321",
    xaxis_rangeslider_visible=False,
    legend=dict(orientation="h", y=1.12, x=0),
    font=dict(family="Vazirmatn", color="#dce8f7"),
    xaxis_title="زمان",
    yaxis_title="قیمت (دلار/اونس)",
    hovermode="x unified"
)
fig.update_xaxes(showgrid=True, gridcolor="#1b3043")
fig.update_yaxes(showgrid=True, gridcolor="#1b3043")
st.plotly_chart(fig, use_container_width=True, config={
    "responsive": True,
    "displaylogo": False,
    "scrollZoom": True
})
st.caption("علامت BUY/SELL و خطوط ENTRY، SL و TP فقط هنگام معتبر بودن داده و فعال بودن سیگنال نمایش داده می‌شوند. این علامت، سیگنال فعلی روی آخرین کندل است و تاریخچه بک‌تست‌شده نیست.")

st.markdown("### 🔎 بررسی منبع دوم قیمت")
try:
    second, err = get_twelvedata(
        chart_interval if chart_interval in ("5m", "15m", "1h", "1d") else "1h"
    )
    if second is not None and not second.empty:
        second_price = float(second["Close"].iloc[-1])
        diff = second_price - candle_close
        st.metric(
            "آخرین قیمت Twelve Data", fmt(second_price),
            f"اختلاف با کندل XAUS: {diff:+.2f}"
        )
    else:
        st.info(f"منبع دوم فعال نیست: {err}")
except Exception as exc:
    st.info(f"منبع دوم در دسترس نیست: {exc}")

st.markdown("### نمودار TradingView")
components.html("""<iframe src="https://www.tradingview.com/widgetembed/?symbol=OANDA%3AXAUUSD&interval=5&theme=dark&style=1&locale=fa_IR&allow_symbol_change=1&hide_top_toolbar=0&hide_side_toolbar=0" width="100%" height="430" frameborder="0" allowtransparency="true" scrolling="no"></iframe>""", height=440)

st.markdown("""<div class="panel"><b>مدیریت ریسک و هشدار</b><br>
<span class="muted">این سامانه فقط تحلیل و سیگنال ارائه می‌کند و سفارش ثبت نمی‌کند.
قیمت XAUS نرخ مرجع میان‌بازاری است، نه قیمت قابل معامله MetaGold.
حدضرر و اهداف بر پایه ATR محاسبه می‌شوند و تضمین سود نیستند.
قبل از استفاده واقعی، قیمت و اسپرد را با حساب دمو MetaGold تطبیق دهید.
این نسخه اصلاح چیدمان و کنترل داده است و هنوز باید پس از استقرار، زنده آزمایش شود.</span></div>""", unsafe_allow_html=True)

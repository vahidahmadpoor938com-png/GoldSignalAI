import os
from datetime import datetime, timezone
import requests
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
import plotly.graph_objects as go

st.set_page_config(page_title="GoldSignal AI | XAUUSD", page_icon="🥇", layout="wide")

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
footer{visibility:hidden}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

def get_json(url, params=None, timeout=15):
    response = requests.get(url, params=params, timeout=timeout, headers={"User-Agent":"GoldSignalAI/1.0"})
    response.raise_for_status()
    return response.json()

@st.cache_data(ttl=60, show_spinner=False)
def get_spot():
    return get_json(f"{BASE}/spot", {"compact":"1"})

@st.cache_data(ttl=60, show_spinner=False)
def get_chart(interval, period):
    return get_json(f"{BASE}/chart", {"symbol":"xau","range":period,"interval":interval})

def to_frame(payload):
    rows = payload.get("points", [])
    if not rows:
        raise ValueError("منبع اصلی کندل معتبری برنگرداند.")
    frame = pd.DataFrame(rows)
    if not {"t","o","h","l","c"}.issubset(frame.columns):
        raise ValueError("ساختار کندل‌های دریافتی معتبر نیست.")
    frame["time"] = pd.to_datetime(frame["t"], unit="s", utc=True)
    for col in ["o","h","l","c"]:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    frame = frame.dropna(subset=["o","h","l","c"]).sort_values("time").drop_duplicates("time")
    return frame.rename(columns={"o":"Open","h":"High","l":"Low","c":"Close"}).set_index("time")[["Open","High","Low","Close"]]

def get_twelvedata(interval, outputsize=300):
    key = st.secrets.get("TWELVEDATA_API_KEY", os.getenv("TWELVEDATA_API_KEY", ""))
    if not key:
        return None, "کلید Twelve Data تنظیم نشده است."
    aliases = {"5m":"5min","15m":"15min","1h":"1h","1d":"1day"}
    payload = get_json("https://api.twelvedata.com/time_series", {
        "symbol":"XAU/USD","interval":aliases.get(interval,"1h"),
        "outputsize":outputsize,"apikey":key,"format":"JSON"
    })
    if payload.get("status") == "error" or "values" not in payload:
        return None, payload.get("message","داده‌ای از Twelve Data دریافت نشد.")
    df = pd.DataFrame(payload["values"])
    df["time"] = pd.to_datetime(df["datetime"], utc=True)
    for col in ["open","high","low","close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna().sort_values("time").set_index("time")
    return df.rename(columns={"open":"Open","high":"High","low":"Low","close":"Close"})[["Open","High","Low","Close"]], None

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
    tr = pd.concat([x["High"]-x["Low"],(x["High"]-prev).abs(),(x["Low"]-prev).abs()],axis=1).max(axis=1)
    x["ATR"] = tr.ewm(alpha=1/14, adjust=False).mean()
    return x

def make_signal(df):
    last = df.iloc[-1]
    bullish = sum([last["EMA20"]>last["EMA50"],last["Close"]>last["EMA20"],last["MACD"]>last["MACD_SIGNAL"],50<=last["RSI"]<=70])
    bearish = sum([last["EMA20"]<last["EMA50"],last["Close"]<last["EMA20"],last["MACD"]<last["MACD_SIGNAL"],30<=last["RSI"]<=50])
    side, score = ("BUY",bullish) if bullish>=3 else (("SELL",bearish) if bearish>=3 else ("WAIT",max(bullish,bearish)))
    entry, atr = float(last["Close"]), max(float(last["ATR"]),float(last["Close"])*0.0005)
    direction = 1 if side=="BUY" else (-1 if side=="SELL" else 0)
    sl = entry-direction*1.5*atr if direction else None
    targets = [entry+direction*r*atr for r in (1.5,3,4.5)] if direction else []
    return {"side":side,"confidence":int(score*25),"entry":entry,"sl":sl,"targets":targets,
            "rsi":float(last["RSI"]),"atr":atr,"trend":"صعودی" if last["EMA20"]>last["EMA50"] else "نزولی",
            "ema20":float(last["EMA20"]),"ema50":float(last["EMA50"])}

def fmt(value):
    return f"{value:,.2f}" if value is not None else "—"

st.markdown("""
<div class="hero"><div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
<div><div style="font-size:27px;font-weight:800">سیگنال هوشمند <span class="gold">طلا</span></div><div class="muted">سامانه تحلیل تکنیکال XAU/USD</div></div>
<div style="text-align:left"><div class="gold" style="font-size:30px">XAUUSD</div><div class="muted">Gold Spot</div></div></div></div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("## ⚙️ تنظیمات تحلیل")
    selected = st.selectbox("تایم‌فریم",list(TIMEFRAMES.keys()),index=0)
    st.caption("منبع اصلی: XAUS · منبع دوم اختیاری: Twelve Data")
    st.markdown("[وب‌سایت Twelve Data](https://twelvedata.com/)")
    st.caption("برای منبع دوم، TWELVEDATA_API_KEY را در Secrets تنظیم کنید.")
    if st.button("🔄 تازه‌سازی داده‌ها"):
        st.cache_data.clear()
        st.rerun()

interval, chart_interval, period = TIMEFRAMES[selected]
try:
    with st.spinner("در حال دریافت داده‌های بازار..."):
        spot = get_spot()
        payload = get_chart(chart_interval,period)
        candles = to_frame(payload)
        if interval=="4h":
            candles = candles.resample("4h").agg({"Open":"first","High":"max","Low":"min","Close":"last"}).dropna()
        candles = indicators(candles)
    state = spot.get("data_state",{})
    spot_price = float(spot.get("spot_usd_oz") or 0)
    age = int(state.get("age_seconds") or 0)
    candle_age = (datetime.now(timezone.utc)-candles.index[-1].to_pydatetime()).total_seconds()
    max_age = 1200 if interval in ("5m","15m") else 10800
    stale = state.get("status")!="fresh" or age>600 or candle_age>max_age
    signal = make_signal(candles)
except Exception as exc:
    st.error(f"دریافت داده بازار ناموفق بود: {exc}")
    st.warning("تا زمان دریافت داده معتبر، سیگنال معاملاتی نمایش داده نمی‌شود.")
    st.stop()

p1,p2,p3=st.columns(3)
p1.metric("قیمت مرجع XAUS (دلار/اونس)",fmt(spot_price))
p2.metric("آخرین بسته‌شدن کندل",fmt(float(candles["Close"].iloc[-1])))
p3.metric("وضعیت داده","تازه" if not stale else "قدیمی / نامعتبر")
st.caption(f"زمان مرجع: {spot.get('price_as_of',spot.get('updated_at','نامشخص'))} · سن داده: {age} ثانیه")

left,right=st.columns([1,2])
with left:
    st.markdown('<div class="panel">',unsafe_allow_html=True)
    st.markdown("### قدرت سیگنال")
    st.progress(signal["confidence"]/100)
    st.markdown(f"<div style='font-size:30px;font-weight:800;color:#00d7a4'>{signal['confidence']}%</div>",unsafe_allow_html=True)
    st.markdown("### روند بازار")
    st.markdown(f"<div style='font-size:23px;color:#00d7a4;font-weight:700'>{signal['trend']}</div>",unsafe_allow_html=True)
    st.markdown(f"<div class='muted'>RSI: {signal['rsi']:.1f} · EMA20: {fmt(signal['ema20'])} · EMA50: {fmt(signal['ema50'])}</div>",unsafe_allow_html=True)
    st.markdown('</div>',unsafe_allow_html=True)
with right:
    label={"BUY":"🟢 BUY LIMIT / خرید","SELL":"🔴 SELL LIMIT / فروش","WAIT":"🟡 WAIT / در انتظار"}[signal["side"]]
    st.markdown(f"<div class='signal'><div style='font-size:25px;font-weight:800'>{label}</div><div class='muted'>تحلیل EMA، RSI، MACD و ATR · {selected}</div></div>",unsafe_allow_html=True)
    if stale: st.error("داده تازه نیست؛ از این سطوح برای معامله استفاده نکنید.")
    elif signal["side"]=="WAIT": st.info("شرایط ورود کامل نیست؛ منتظر تأیید بیشتر بمانید.")
    else: st.success("داده تازه است؛ اسپرد و اختلاف قیمت بروکر را بررسی کنید.")
    cols=st.columns(5)
    vals=[("ورود",signal["entry"]),("حد ضرر",signal["sl"]),("TP1",signal["targets"][0] if signal["targets"] else None),("TP2",signal["targets"][1] if signal["targets"] else None),("TP3",signal["targets"][2] if signal["targets"] else None)]
    for col,(name,val) in zip(cols,vals):
        col.metric(name,fmt(val) if not stale and (name in ("ورود","حد ضرر") or signal["side"]!="WAIT") else "—")

st.markdown("### 📊 نمودار کندلی XAU/USD")
fig=go.Figure(data=[go.Candlestick(x=candles.index,open=candles["Open"],high=candles["High"],low=candles["Low"],close=candles["Close"],name="XAU/USD")])
fig.add_trace(go.Scatter(x=candles.index,y=candles["EMA20"],name="EMA 20",line=dict(width=1.5)))
fig.add_trace(go.Scatter(x=candles.index,y=candles["EMA50"],name="EMA 50",line=dict(width=1.5)))
if not stale and signal["side"]!="WAIT":
    fig.add_hline(y=signal["entry"],line_dash="dash",annotation_text="ENTRY")
    fig.add_hline(y=signal["sl"],line_dash="dash",line_color="red",annotation_text="SL")
    for i,target in enumerate(signal["targets"],1):
        fig.add_hline(y=target,line_dash="dot",line_color="#00d7a4",annotation_text=f"TP{i}")
fig.update_layout(template="plotly_dark",height=470,margin=dict(l=8,r=8,t=20,b=8),paper_bgcolor="#071321",plot_bgcolor="#071321",xaxis_rangeslider_visible=False,legend=dict(orientation="h",y=1.08,x=0),font=dict(family="Vazirmatn",color="#dce8f7"))
st.plotly_chart(fig,use_container_width=True)

st.markdown("### 🔎 بررسی منبع دوم قیمت")
try:
    second,err=get_twelvedata(chart_interval if chart_interval in ("5m","15m","1h","1d") else "1h")
    if second is not None and not second.empty:
        second_price=float(second["Close"].iloc[-1])
        diff=second_price-float(candles["Close"].iloc[-1])
        st.metric("آخرین قیمت Twelve Data",fmt(second_price),f"اختلاف با کندل XAUS: {diff:+.2f}")
    else: st.info(f"منبع دوم فعال نیست: {err}")
except Exception as exc: st.info(f"منبع دوم در دسترس نیست: {exc}")

st.markdown("### نمودار TradingView")
components.html("""<iframe src="https://www.tradingview.com/widgetembed/?symbol=OANDA%3AXAUUSD&interval=5&theme=dark&style=1&locale=fa_IR&allow_symbol_change=1&hide_top_toolbar=0&hide_side_toolbar=0" width="100%" height="430" frameborder="0" allowtransparency="true" scrolling="no"></iframe>""",height=440)
st.markdown("""<div class="panel"><b>مدیریت ریسک و هشدار</b><br><span class="muted">این سامانه فقط تحلیل و سیگنال ارائه می‌کند و سفارش ثبت نمی‌کند. قیمت XAUS نرخ مرجع میان‌بازاری است، نه قیمت قابل معامله MetaGold. حدضرر و اهداف بر پایه ATR محاسبه می‌شوند و تضمین سود نیستند. پیش از استفاده واقعی، اختلاف قیمت، اسپرد و زمان‌بندی کندل‌ها را با حساب دمو MetaGold بررسی کنید.</span></div>""",unsafe_allow_html=True)

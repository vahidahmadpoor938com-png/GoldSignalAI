import os
from datetime import datetime, timedelta, timezone
import requests
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="GoldSignal AI | XAUUSD", page_icon="🥇", layout="wide", initial_sidebar_state="collapsed")
API = "https://api.marketapi.app/v1"
TFS = {"۵ دقیقه": ("M5", 5), "۱۵ دقیقه": ("M15", 5), "۱ ساعت": ("H1", 92), "۴ ساعت": ("H4", 92), "روزانه": ("D1", 365)}

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@300;400;500;600;700&display=swap');
html,body,[class*="css"]{font-family:'Vazirmatn',sans-serif;direction:rtl}
.stApp{background:radial-gradient(circle at 85% 0%,#14243a 0,#06111f 38%,#030914 100%);color:#edf3ff}
.block-container{max-width:1180px;padding-top:.8rem;padding-bottom:1.2rem}
.hero,.panel{background:linear-gradient(120deg,#081321,#0d1d30);border:1px solid #253b50;border-radius:16px;padding:14px;margin-bottom:10px}
.gold{color:#ffbf26;font-weight:700}.signal{border:1px solid #00c995;border-radius:14px;background:#08272b;padding:13px;text-align:center}
.muted{color:#9eafc5;font-size:11px}
div[data-testid="stMetric"]{background:#071522;border:1px solid #20384b;padding:8px;border-radius:11px}
[data-testid="stMetricLabel"]{font-size:11px!important}[data-testid="stMetricValue"]{font-size:18px!important}
.stButton>button{background:linear-gradient(90deg,#f6ae18,#ffd45b);color:#17120a;border:0;border-radius:10px;font-weight:700;min-height:40px;font-size:13px}
@media(max-width:700px){.block-container{padding-left:.6rem;padding-right:.6rem}[data-testid="stHorizontalBlock"]{flex-wrap:wrap;gap:.4rem}[data-testid="stColumn"]{min-width:min(100%,125px)!important;flex:1 1 125px!important}}
footer{visibility:hidden}
</style>""", unsafe_allow_html=True)

def api_key():
    key = os.getenv("MARKETAPI_KEY", "")
    try:
        key = key or st.secrets.get("MARKETAPI_KEY", "")
    except Exception:
        pass
    return key.strip()

def request_api(path, params, key):
    r = requests.get(API + path, params=params, timeout=15,
                     headers={"Authorization": f"Bearer {key}", "User-Agent": "GoldSignalAI/2.0"})
    r.raise_for_status()
    obj = r.json()
    if not isinstance(obj, dict) or obj.get("status") == "error":
        raise ValueError(obj.get("detail", obj.get("message", "پاسخ نامعتبر MarketAPI")) if isinstance(obj, dict) else "پاسخ نامعتبر")
    return obj

@st.cache_data(ttl=180, show_spinner=False)
def quote_data(key):
    obj = request_api("/prices/latest", {"symbols": "XAUUSD"}, key)
    rows = obj.get("data") or []
    if not rows:
        raise ValueError("قیمت زنده XAUUSD در پاسخ وجود ندارد.")
    q = rows[0]
    bid = float(q["bid"]) if q.get("bid") else None
    ask = float(q["ask"]) if q.get("ask") else None
    last = float(q["last"]) if q.get("last") else None
    price = last or ((bid + ask) / 2 if bid is not None and ask is not None else None)
    if not price:
        raise ValueError("قیمت معتبر دریافت نشد.")
    return {"price": price, "bid": bid, "ask": ask, "time": q.get("time"), "status": q.get("status", "UNKNOWN")}

@st.cache_data(ttl=300, show_spinner=False)
def candles_data(key, tf, days):
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    params = {"symbol": "XAUUSD", "timeframe": tf,
              "from": start.isoformat(timespec="seconds").replace("+00:00", "Z"),
              "to": end.isoformat(timespec="seconds").replace("+00:00", "Z")}
    obj = request_api("/bars", params, key)
    rows = obj.get("data") or obj.get("bars") or obj.get("results") or []
    if isinstance(rows, dict):
        rows = rows.get("bars") or rows.get("data") or []
    if not rows:
        raise ValueError("کندل‌ها دریافت نشدند؛ دسترسی read:ohlcv و نماد XAUUSD را بررسی کنید.")
    df = pd.DataFrame(rows)
    names = {"time": ("time", "t", "timestamp", "datetime"),
             "Open": ("open", "o"), "High": ("high", "h"),
             "Low": ("low", "l"), "Close": ("close", "c")}
    for dest, candidates in names.items():
        src = next((c for c in candidates if c in df.columns), None)
        if src is None:
            raise ValueError("ساختار کندل ناشناخته است: " + ", ".join(map(str, df.columns)))
        df[dest] = df[src]
    if pd.api.types.is_numeric_dtype(df["time"]):
        unit = "ms" if float(df["time"].dropna().iloc[-1]) > 1e11 else "s"
        df["time"] = pd.to_datetime(df["time"], unit=unit, utc=True)
    else:
        df["time"] = pd.to_datetime(df["time"], utc=True)
    for c in ("Open", "High", "Low", "Close"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return (df.dropna(subset=["time", "Open", "High", "Low", "Close"])
              .sort_values("time").drop_duplicates("time").set_index("time")
              [["Open", "High", "Low", "Close"]])

def analyse(df):
    x = df.copy()
    x["EMA20"] = x.Close.ewm(span=20, adjust=False).mean()
    x["EMA50"] = x.Close.ewm(span=50, adjust=False).mean()
    d = x.Close.diff()
    up = d.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    x["RSI"] = (100 - 100/(1 + up/down.replace(0, float("nan")))).fillna(50)
    macd = x.Close.ewm(span=12, adjust=False).mean() - x.Close.ewm(span=26, adjust=False).mean()
    x["MACD"], x["MACD_SIGNAL"] = macd, macd.ewm(span=9, adjust=False).mean()
    prev = x.Close.shift(1)
    tr = pd.concat([x.High-x.Low, (x.High-prev).abs(), (x.Low-prev).abs()], axis=1).max(axis=1)
    x["ATR"] = tr.ewm(alpha=1/14, adjust=False).mean()
    last = x.iloc[-1]
    bull = sum([last.EMA20 > last.EMA50, last.Close > last.EMA20, last.MACD > last.MACD_SIGNAL, 50 <= last.RSI <= 70])
    bear = sum([last.EMA20 < last.EMA50, last.Close < last.EMA20, last.MACD < last.MACD_SIGNAL, 30 <= last.RSI <= 50])
    side, score = ("BUY", bull) if bull >= 3 else (("SELL", bear) if bear >= 3 else ("WAIT", max(bull, bear)))
    entry = float(last.Close)
    atr = max(float(last.ATR), entry * .0005)
    direction = 1 if side == "BUY" else (-1 if side == "SELL" else 0)
    sl = entry - direction * 1.5 * atr if direction else None
    tps = [entry + direction * r * atr for r in (1.5, 3, 4.5)] if direction else []
    return x, {"side": side, "confidence": score*25, "entry": entry, "sl": sl, "tps": tps,
               "rsi": float(last.RSI), "ema20": float(last.EMA20), "ema50": float(last.EMA50),
               "trend": "صعودی" if last.EMA20 > last.EMA50 else "نزولی"}

def money(v):
    return f"{v:,.2f}" if v is not None else "—"

st.markdown('<div class="hero"><b style="font-size:21px">سیگنال هوشمند <span class="gold">طلا</span></b><br><span class="muted">سامانه تحلیل تکنیکال XAU/USD · MarketAPI</span></div>', unsafe_allow_html=True)
with st.sidebar:
    st.markdown("## تنظیمات")
    tf_label = st.selectbox("تایم‌فریم", list(TFS.keys()), index=0)
    st.caption("منبع داده: MarketAPI")
    if st.button("تازه‌سازی دستی"):
        st.cache_data.clear()
        st.rerun()

# Refresh UI every 60s; API responses are cached to limit credit usage.
st_autorefresh(interval=60_000, key="market_refresh")
key = api_key()
if not key:
    st.warning("کلید API هنوز تنظیم نشده است. ابتدا کلید رایگان MarketAPI را بسازید و در Streamlit Secrets با نام MARKETAPI_KEY ذخیره کنید.")
    st.markdown("[ورود به MarketAPI و ساخت کلید رایگان](https://app.marketapi.app/)")
    st.stop()

tf, days = TFS[tf_label]
try:
    with st.spinner("دریافت قیمت و کندل‌های طلا..."):
        q = quote_data(key)
        raw = candles_data(key, tf, days)
        if len(raw) < 55:
            raise ValueError("برای تحلیل، حداقل ۵۵ کندل لازم است.")
        df, sig = analyse(raw)
except Exception as e:
    st.error(f"خطا در دریافت داده MarketAPI: {e}")
    st.info("در صورت خطای دسترسی، در تنظیمات API کلید باید مجوزهای read:latest و read:ohlcv فعال باشند.")
    st.stop()

qt = pd.to_datetime(q["time"], utc=True, errors="coerce")
q_age = (datetime.now(timezone.utc)-qt.to_pydatetime()).total_seconds() if not pd.isna(qt) else 999999
c_age = (datetime.now(timezone.utc)-df.index[-1].to_pydatetime()).total_seconds()
limits = {"M5": 1200, "M15": 3600, "H1": 21600, "H4": 64800, "D1": 172800}
closed = q["status"] == "MARKET_CLOSED"
stale = (q["status"] not in ("LIVE", "MARKET_CLOSED") or q_age > 600 or
         c_age > (max(limits[tf], 72*3600) if closed else limits[tf]))
price, close = q["price"], float(df.Close.iloc[-1])
gap = abs(price-close)/close*100 if close else 999
if gap > 1.2:
    stale = True

a,b,c = st.columns(3)
a.metric("قیمت MarketAPI", money(price))
b.metric("Bid / Ask", f"{money(q['bid'])} / {money(q['ask'])}")
c.metric("وضعیت", "بازار بسته" if closed else ("زنده" if not stale else "قدیمی/نامعتبر"))
st.caption(f"زمان قیمت: {q['time'] or 'نامشخص'} UTC · سن قیمت: {int(q_age) if q_age < 999999 else 'نامشخص'} ثانیه · آخرین کندل: {df.index[-1].strftime('%Y-%m-%d %H:%M UTC')} · اختلاف قیمت و کندل: {gap:.2f}%")

l,r = st.columns([1,2])
with l:
    st.markdown('<div class="panel"><b>قدرت سیگنال</b>', unsafe_allow_html=True)
    st.progress(sig["confidence"]/100)
    st.markdown(f'<b style="font-size:23px;color:#00d7a4">{sig["confidence"]}%</b><br><b>روند: {sig["trend"]}</b><br><span class="muted">RSI {sig["rsi"]:.1f} · EMA20 {money(sig["ema20"])} · EMA50 {money(sig["ema50"])}</span></div>', unsafe_allow_html=True)
with r:
    label = {"BUY":"🟢 BUY / خرید","SELL":"🔴 SELL / فروش","WAIT":"🟡 WAIT / انتظار"}[sig["side"]]
    st.markdown(f'<div class="signal"><b style="font-size:21px">{label}</b><br><span class="muted">EMA · RSI · MACD · ATR · {tf_label}</span></div>', unsafe_allow_html=True)
    if stale: st.error("داده قدیمی یا ناسازگار است؛ سطوح ورود و خروج غیرفعال‌اند.")
    elif sig["side"] == "WAIT": st.info("شرایط ورود کامل نیست.")
    else: st.success("داده قابل قبول است؛ اسپرد MetaGold را پیش از معامله بررسی کنید.")
    cs = st.columns(5)
    levels = [("ورود",sig["entry"]),("حدضرر",sig["sl"]),("TP1",sig["tps"][0] if sig["tps"] else None),("TP2",sig["tps"][1] if sig["tps"] else None),("TP3",sig["tps"][2] if sig["tps"] else None)]
    for col,(name,val) in zip(cs,levels):
        col.metric(name, money(val) if not stale and sig["side"] != "WAIT" else "—")

st.markdown("### نمودار XAU/USD و محل سیگنال")
fig = go.Figure()
fig.add_trace(go.Candlestick(x=df.index,open=df.Open,high=df.High,low=df.Low,close=df.Close,name="XAUUSD"))
fig.add_trace(go.Scatter(x=df.index,y=df.EMA20,name="EMA20",line=dict(width=1.2)))
fig.add_trace(go.Scatter(x=df.index,y=df.EMA50,name="EMA50",line=dict(width=1.2)))
if not stale and sig["side"] in ("BUY","SELL"):
    buy = sig["side"] == "BUY"
    y = float(df.Low.iloc[-1])*.999 if buy else float(df.High.iloc[-1])*1.001
    fig.add_trace(go.Scatter(x=[df.index[-1]],y=[y],mode="markers+text",name="سیگنال",
        text=["BUY / خرید" if buy else "SELL / فروش"],textposition="bottom center" if buy else "top center",
        marker=dict(symbol="triangle-up" if buy else "triangle-down",size=15,color="#00d7a4" if buy else "#ff5364")))
    for name,val,color,dash in [("ENTRY",sig["entry"],"#f6c344","dash"),("SL",sig["sl"],"#ff5364","dash"),
        ("TP1",sig["tps"][0],"#00d7a4","dot"),("TP2",sig["tps"][1],"#00d7a4","dot"),("TP3",sig["tps"][2],"#00d7a4","dot")]:
        fig.add_hline(y=val,line_dash=dash,line_color=color,annotation_text=f"{name} {val:.2f}")
else:
    fig.add_annotation(text="سیگنال فعال نیست؛ داده قدیمی است یا شرایط ورود کامل نیست.",xref="paper",yref="paper",x=.5,y=1.08,showarrow=False)
fig.update_layout(template="plotly_dark",height=450,margin=dict(l=8,r=55,t=35,b=8),paper_bgcolor="#071321",plot_bgcolor="#071321",
    xaxis_rangeslider_visible=False,legend=dict(orientation="h",y=1.12,x=0),font=dict(family="Vazirmatn",size=11,color="#dce8f7"),
    xaxis_title="زمان",yaxis_title="قیمت (دلار/اونس)",hovermode="x unified")
fig.update_xaxes(showgrid=True,gridcolor="#1b3043")
fig.update_yaxes(showgrid=True,gridcolor="#1b3043")
st.plotly_chart(fig,use_container_width=True,config={"responsive":True,"displaylogo":False,"scrollZoom":True})
st.caption("منبع قیمت و کندل MarketAPI است. سیگنال روی آخرین کندل معتبر نمایش داده می‌شود و نتیجه بک‌تست نیست.")
st.markdown('<div class="panel"><b>مدیریت ریسک</b><br><span class="muted">این سامانه فقط تحلیل می‌کند و سفارش ثبت نمی‌کند. قیمت MarketAPI ممکن است با قیمت اجرایی MetaGold متفاوت باشد. حدضرر و اهداف بر پایه ATR هستند و تضمین سود نیستند. ابتدا روی حساب دمو آزمایش کنید.</span></div>',unsafe_allow_html=True)

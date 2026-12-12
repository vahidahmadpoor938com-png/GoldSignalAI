import os
from datetime import datetime, timezone
from typing import Optional

import pandas as pd
import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from dotenv import load_dotenv

load_dotenv()

APP_NAME = "GoldSignal AI"
API_KEY = os.getenv("TWELVEDATA_API_KEY", "").strip()
SYMBOL = os.getenv("GOLD_SYMBOL", "XAU/USD")
BASE_URL = "https://api.twelvedata.com/time_series"

app = FastAPI(title=APP_NAME)

HTML = r"""<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>GoldSignal AI</title>
<script src="https://cdn.jsdelivr.net/npm/lightweight-charts@4.2.2/dist/lightweight-charts.standalone.production.js"></script>
<style>
*{box-sizing:border-box}body{margin:0;background:#0b1220;color:#e8eef8;font-family:Tahoma,Arial,sans-serif}
header{padding:18px 16px;background:#111c2f;border-bottom:1px solid #26344c}
h1{font-size:21px;margin:0 0 7px}.sub{color:#9eafc8;font-size:12px}
main{max-width:980px;margin:auto;padding:14px;display:grid;gap:14px}
.card{background:#121e31;border:1px solid #263750;border-radius:14px;padding:15px}
.row{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.signal{font-size:28px;font-weight:bold}.buy{color:#34d399}.sell{color:#fb7185}.wait{color:#fbbf24}
.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin-top:12px}
.metric{background:#0b1628;padding:11px;border-radius:10px}.metric small{display:block;color:#9eafc8;margin-bottom:7px}
.metric b{font-size:16px;overflow-wrap:anywhere}
button,select{background:#203553;color:#fff;border:1px solid #395474;border-radius:9px;padding:10px 13px;font-size:14px}
button{cursor:pointer;background:#2563eb;border:0}#chart{height:310px;margin-top:12px}
.note{font-size:12px;line-height:1.9;color:#aab9ce}.status{font-size:12px;color:#aab9ce}
@media(min-width:700px){.grid{grid-template-columns:repeat(4,1fr)}}
</style></head>
<body>
<header><h1>🥇 GoldSignal AI</h1><div class="sub">تحلیل و سیگنال طلا XAU/USD | نسخه آزمایشی</div></header>
<main>
<section class="card">
 <div class="row"><div><b>وضعیت تحلیل</b><div class="status" id="updated">در انتظار دریافت اطلاعات...</div></div>
 <div class="row"><select id="tf"><option value="15min">۱۵ دقیقه</option><option value="1h">۱ ساعت</option><option value="4h">۴ ساعت</option></select><button onclick="refresh()">تحلیل مجدد</button></div></div>
 <div style="margin-top:16px"><div class="sub">سیگنال فعلی</div><div class="signal wait" id="signal">در حال بررسی</div><div class="status" id="reason">—</div></div>
 <div class="grid">
  <div class="metric"><small>قیمت آخر</small><b id="price">—</b></div>
  <div class="metric"><small>حد ورود پیشنهادی</small><b id="entry">—</b></div>
  <div class="metric"><small>حد ضرر (ATR)</small><b id="sl">—</b></div>
  <div class="metric"><small>هدف اول (RR 1:1)</small><b id="tp1">—</b></div>
  <div class="metric"><small>هدف دوم (RR 1:2)</small><b id="tp2">—</b></div>
  <div class="metric"><small>RSI</small><b id="rsi">—</b></div>
  <div class="metric"><small>EMA 20 / EMA 50</small><b id="ema">—</b></div>
  <div class="metric"><small>داده</small><b id="source">—</b></div>
 </div>
</section>
<section class="card"><div class="row"><b>نمودار کندل XAU/USD</b><span class="status">قیمت منبع داده</span></div><div id="chart"></div></section>
<section class="card note">
 <b>نکته مهم:</b> این نسخه فقط تحلیل و سیگنال آزمایشی تولید می‌کند و هیچ معامله‌ای باز نمی‌کند.
برای دریافت قیمت زنده باید کلید API معتبر Twelve Data در فایل تنظیمات وارد شود. بدون کلید، پنل داده نمونه را نشان می‌دهد و آن را به‌عنوان قیمت زنده معرفی نمی‌کند. قیمت Twelve Data ممکن است با قیمت اختصاصی بروکر MetaGold در MT5 تفاوت داشته باشد.
<br>سیگنال‌ها قطعی نیستند؛ پیش از هر تصمیم، قیمت و اسپرد را در پلتفرم بروکر بررسی کنید.
</section>
</main>
<script>
let chart, candleSeries;
function initChart(){
 const el=document.getElementById('chart');
 chart=LightweightCharts.createChart(el,{width:el.clientWidth,height:310,layout:{background:{color:'#121e31'},textColor:'#cbd5e1'},grid:{vertLines:{color:'#263750'},horzLines:{color:'#263750'}},rightPriceScale:{borderColor:'#39506d'},timeScale:{borderColor:'#39506d',timeVisible:true}});
 candleSeries=chart.addCandlestickSeries({upColor:'#22c55e',downColor:'#fb7185',borderUpColor:'#22c55e',borderDownColor:'#fb7185',wickUpColor:'#22c55e',wickDownColor:'#fb7185'});
 window.addEventListener('resize',()=>chart.applyOptions({width:el.clientWidth}));
}
function fmt(v){return v===null||v===undefined?'—':Number(v).toFixed(2)}
async function refresh(){
 const tf=document.getElementById('tf').value;
 document.getElementById('updated').textContent='در حال دریافت داده...';
 try{
  const r=await fetch('/api/analyze?interval='+encodeURIComponent(tf));
  const d=await r.json(); if(!r.ok) throw new Error(d.detail||'خطا در دریافت داده');
  const s=document.getElementById('signal'); s.textContent=d.signal_fa; s.className='signal '+(d.signal==='BUY'?'buy':d.signal==='SELL'?'sell':'wait');
  document.getElementById('reason').textContent=d.reason;
  document.getElementById('price').textContent=fmt(d.price);
  document.getElementById('entry').textContent=fmt(d.entry);
  document.getElementById('sl').textContent=fmt(d.stop_loss);
  document.getElementById('tp1').textContent=fmt(d.take_profit_1);
  document.getElementById('tp2').textContent=fmt(d.take_profit_2);
  document.getElementById('rsi').textContent=fmt(d.rsi);
  document.getElementById('ema').textContent=fmt(d.ema20)+' / '+fmt(d.ema50);
  document.getElementById('source').textContent=d.is_demo?'نمونه آزمایشی':'Twelve Data';
  document.getElementById('updated').textContent='آخرین به‌روزرسانی: '+new Date().toLocaleString('fa-IR');
  candleSeries.setData(d.candles);
 }catch(e){document.getElementById('updated').textContent='خطا: '+e.message;document.getElementById('signal').textContent='داده دریافت نشد';}
}
initChart();refresh();setInterval(refresh,60000);
</script></body></html>"""

def demo_data(n=180):
    # Synthetic candles solely for testing the interface; never presented as live market data.
    import math, random
    random.seed(7)
    rows=[]
    now=int(datetime.now(timezone.utc).timestamp())
    price=2650.0
    for i in range(n):
        drift=0.08*math.sin(i/9)+random.uniform(-1.7,1.7)
        o=price
        c=max(1, o+drift)
        h=max(o,c)+random.uniform(0.1,1.2)
        l=min(o,c)-random.uniform(0.1,1.2)
        rows.append({"datetime":now-(n-i)*900,"open":o,"high":h,"low":l,"close":c})
        price=c
    return pd.DataFrame(rows)

def get_data(interval: str):
    if interval not in {"15min","1h","4h"}:
        raise HTTPException(400, "تایم‌فریم نامعتبر است")
    if not API_KEY:
        return demo_data(), True
    params={"symbol":SYMBOL,"interval":interval,"outputsize":200,"apikey":API_KEY,"format":"JSON"}
    try:
        response=requests.get(BASE_URL,params=params,timeout=20)
        response.raise_for_status()
        payload=response.json()
        if "values" not in payload:
            raise ValueError(payload.get("message","پاسخ نامعتبر از سرویس قیمت"))
        df=pd.DataFrame(payload["values"])
        for c in ["open","high","low","close"]:
            df[c]=pd.to_numeric(df[c],errors="coerce")
        df["datetime"]=pd.to_datetime(df["datetime"],utc=True).astype("int64")//10**9
        df=df.dropna().sort_values("datetime").reset_index(drop=True)
        if len(df)<60: raise ValueError("تعداد کندل کافی نیست")
        return df, False
    except Exception as e:
        raise HTTPException(502, f"خطا در منبع قیمت: {str(e)}")

def indicators(df):
    x=df.copy()
    close=x.close
    x["ema20"]=close.ewm(span=20,adjust=False).mean()
    x["ema50"]=close.ewm(span=50,adjust=False).mean()
    delta=close.diff()
    gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False).mean()
    loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean()
    rs=gain/loss.replace(0,1e-12)
    x["rsi"]=100-(100/(1+rs))
    fast=close.ewm(span=12,adjust=False).mean()
    slow=close.ewm(span=26,adjust=False).mean()
    x["macd"]=fast-slow
    x["signal_line"]=x.macd.ewm(span=9,adjust=False).mean()
    prev=x.close.shift(1)
    tr=pd.concat([(x.high-x.low),(x.high-prev).abs(),(x.low-prev).abs()],axis=1).max(axis=1)
    x["atr"]=tr.ewm(alpha=1/14,adjust=False).mean()
    return x.dropna().reset_index(drop=True)

@app.get("/", response_class=HTMLResponse)
def home():
    return HTML

@app.get("/api/analyze")
def analyze(interval: str="15min"):
    df,is_demo=get_data(interval)
    x=indicators(df)
    last=x.iloc[-1]
    bullish=last.ema20>last.ema50 and last.macd>last.signal_line and 50<last.rsi<70
    bearish=last.ema20<last.ema50 and last.macd<last.signal_line and 30<last.rsi<50
    if bullish:
        signal="BUY"; fa="خرید (BUY)"; reason="روند صعودی؛ EMA و MACD همسو هستند و RSI تأیید نسبی می‌دهد."
    elif bearish:
        signal="SELL"; fa="فروش (SELL)"; reason="روند نزولی؛ EMA و MACD همسو هستند و RSI تأیید نسبی می‌دهد."
    else:
        signal="WAIT"; fa="عدم ورود (WAIT)"; reason="شرایط اندیکاتورها هم‌جهت نیست؛ بهتر است فعلاً منتظر بمانید."
    price=float(last.close); atr=float(last.atr)
    if signal=="BUY":
        sl=price-1.5*atr; tp1=price+1.5*atr; tp2=price+3*atr
    elif signal=="SELL":
        sl=price+1.5*atr; tp1=price-1.5*atr; tp2=price-3*atr
    else:
        sl=tp1=tp2=None
    candles=[{"time":int(r.datetime),"open":float(r.open),"high":float(r.high),"low":float(r.low),"close":float(r.close)} for r in df.tail(160).itertuples()]
    return {"symbol":SYMBOL,"interval":interval,"signal":signal,"signal_fa":fa,"reason":reason,
            "price":price,"entry":price if signal!="WAIT" else None,"stop_loss":sl,
            "take_profit_1":tp1,"take_profit_2":tp2,"rsi":float(last.rsi),
            "ema20":float(last.ema20),"ema50":float(last.ema50),
            "candles":candles,"is_demo":is_demo,
            "updated_at":datetime.now(timezone.utc).isoformat()}

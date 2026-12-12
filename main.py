
import streamlit.components.v1 as components
import streamlit as st
import yfinance as yf
import pandas as pd

st.set_page_config(
    page_title="GoldSignal",
    page_icon="🥇",
    layout="wide"
)

st.subheader("ربات هوشمند تحلیل و سیگنال طلا")

st.subheader("📈 نمودار زنده طلا - TradingView")

components.html("""
<iframe
src="https://www.tradingview.com/widgetembed/?symbol=OANDA%3AXAUUSD&interval=15&theme=dark&style=1&locale=fa_IR&allow_symbol_change=1&hide_top_toolbar=0&hide_side_toolbar=0"
width="100%"
height="550"
frameborder="0"
allowtransparency="true"
scrolling="no">
</iframe>
""", height=560)

st.title("🥇 ربات هوشمند سیگنال طلا")
st.caption("تحلیل تکنیکال XAUUSD")

period = st.selectbox(
    "بازه زمانی",
    ["5m", "15m", "30m", "1h", "4h", "1d"],
    index=1
)

if st.button("دریافت تحلیل و سیگنال"):
    with st.spinner("در حال تحلیل بازار..."):
        try:
            data = yf.download(
                "GC=F",
                period="5d",
                interval="15m",
                progress=False
            )

            if data.empty:
                st.error("داده قیمت دریافت نشد.")
            else:
                close = data["Close"].squeeze()
                ema20 = close.ewm(span=20).mean()
                ema50 = close.ewm(span=50).mean()

                price = float(close.iloc[-1])
                fast = float(ema20.iloc[-1])
                slow = float(ema50.iloc[-1])

                st.metric("قیمت آخر طلا", f"${price:.2f}")

                if fast > slow and price > fast:
                    st.success("سیگنال: خرید (BUY)")
                elif fast < slow and price < fast:
                    st.error("سیگنال: فروش (SELL)")
                else:
                    st.warning("سیگنال: انتظار (WAIT)")

                st.write("EMA 20:", round(fast, 2))
                st.write("EMA 50:", round(slow, 2))

                st.line_chart(close)
        except Exception as e:
            st.error(f"خطا در دریافت اطلاعات: {e}")

st.info("این نسخه آزمایشی است؛ قیمت آن لزوماً قیمت لحظه‌ای MetaGold نیست.")


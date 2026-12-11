import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from plotly.subplots import make_subplots

# Borsa Intelligence | Binance public spot data + technical screening
ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB = DATA_DIR / "borsa_intelligence.db"
# Public market-data endpoints. Binance recommends data-api.binance.vision for public market data.
# Alternate official REST hosts are tried only if the primary host is unreachable.
BASE_URLS = [
    "https://data-api.binance.vision",
    "https://api-gcp.binance.com",
    "https://api1.binance.com",
    "https://api2.binance.com",
    "https://api3.binance.com",
    "https://api4.binance.com",
    "https://api.binance.com",
]
APP_VERSION = "3.0.0"

st.set_page_config(page_title="Borsa Intelligence", page_icon="📈", layout="wide", initial_sidebar_state="expanded")

# Premium navy terminal styling, with responsive Streamlit layout.
def binance_get(path, params=None, timeout=15):
    """Fetch public Binance market data, trying official hosts in order."""
    errors = []
    for base in BASE_URLS:
        try:
            response = requests.get(f"{base}{path}", params=params, timeout=timeout,
                                    headers={"User-Agent": "BorsaIntelligence/3.0"})
            response.raise_for_status()
            return response, base
        except requests.RequestException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            errors.append(f"{base}: HTTP {status}" if status else f"{base}: {exc.__class__.__name__}")
    raise RuntimeError("Binance public veri uç noktalarına erişilemedi. " + " | ".join(errors))


st.markdown("""
<style>
:root { color-scheme: dark; }
.stApp { background: radial-gradient(circle at 15% 0%, #142744 0, #0b1424 42%, #080f1c 100%); color: #e8eef8; }
[data-testid="stHeader"] { background: rgba(8,15,28,.88); }
[data-testid="stSidebar"] { background: #0d192b; border-right: 1px solid #20334e; }
.block-container { padding-top: 1.35rem; padding-bottom: 2.5rem; max-width: 1500px; }
.bi-hero { padding: 1.15rem 1.35rem; border: 1px solid #263d5c; border-radius: 18px; background: linear-gradient(120deg, rgba(22,43,71,.98), rgba(12,25,43,.96)); margin-bottom: 1rem; }
.bi-kicker { color: #7dd3fc; font-size: .72rem; letter-spacing: .16em; font-weight: 800; }
.bi-title { font-size: clamp(1.65rem, 3vw, 2.5rem); font-weight: 850; letter-spacing: .025em; color: #f3f7ff; margin: .2rem 0; }
.bi-sub { color: #a7b8ce; font-size: .92rem; }
[data-testid="stMetric"] { background: linear-gradient(145deg,#14243a,#101c2e); border: 1px solid #2a4161; padding: 14px 16px; border-radius: 14px; }
[data-testid="stMetricLabel"] { color: #9fb2ca !important; }
[data-testid="stMetricValue"] { color: #f1f6ff !important; }
[data-testid="stMetricDelta"] { font-size: .82rem; }
.stButton > button, .stDownloadButton > button { border-radius: 10px; border: 1px solid #31547b; background: linear-gradient(120deg,#1d4e89,#2563a6); color: white; font-weight: 700; }
.stButton > button:hover { border-color: #60a5fa; color: white; }
div[data-testid="stDataFrame"] { border: 1px solid #243a56; border-radius: 12px; overflow: hidden; }
.stTabs [data-baseweb="tab-list"] { gap: 8px; }
.stTabs [data-baseweb="tab"] { background: #111f32; border: 1px solid #263d5c; border-radius: 10px 10px 0 0; padding: 9px 14px; }
.stTabs [aria-selected="true"] { background: #1b3b61 !important; }
.bi-note { color:#9fb2ca; font-size:.82rem; }
.bi-card { border:1px solid #263d5c; border-radius:14px; background:#101d30; padding:14px 16px; }
div[data-testid="stAlert"] { border-radius: 12px; }
footer { visibility: hidden; }
</style>
""", unsafe_allow_html=True)


def db_init():
    with sqlite3.connect(DB) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS scan_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT, scanned_at TEXT NOT NULL,
            symbol TEXT NOT NULL, price REAL, change_24h REAL, quote_volume REAL,
            status TEXT, rsi REAL, macd_hist REAL, support REAL, resistance REAL,
            entry_low REAL, entry_high REAL, target1 REAL, target2 REAL, stop REAL
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS paper_positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
            symbol TEXT NOT NULL, entry REAL NOT NULL, quantity REAL NOT NULL,
            target1 REAL, target2 REAL, stop REAL, status TEXT NOT NULL DEFAULT 'AÇIK',
            closed_at TEXT, exit_price REAL
        )""")


def save_snapshot(rows):
    if rows is None or rows.empty:
        return
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = []
    for r in rows.to_dict("records"):
        payload.append((now, r.get("symbol"), r.get("price"), r.get("change_24h"), r.get("quote_volume"),
                        r.get("status"), r.get("rsi"), r.get("macd_hist"), r.get("support"), r.get("resistance"),
                        r.get("entry_low"), r.get("entry_high"), r.get("target1"), r.get("target2"), r.get("stop")))
    with sqlite3.connect(DB) as con:
        con.executemany("""INSERT INTO scan_snapshots
            (scanned_at,symbol,price,change_24h,quote_volume,status,rsi,macd_hist,support,resistance,entry_low,entry_high,target1,target2,stop)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", payload)


@st.cache_data(ttl=60, show_spinner=False)
def get_exchange_symbols():
    r, _source = binance_get("/api/v3/exchangeInfo", timeout=20)
    data = r.json()
    symbols = []
    for x in data.get("symbols", []):
        sym = x.get("symbol", "")
        if (x.get("status") == "TRADING" and x.get("quoteAsset") == "USDT"
                and x.get("isSpotTradingAllowed", True)
                and not any(tag in sym for tag in ("UPUSDT", "DOWNUSDT", "BULLUSDT", "BEARUSDT"))):
            symbols.append(sym)
    return sorted(set(symbols))


@st.cache_data(ttl=60, show_spinner=False)
def get_all_24h_tickers():
    r, _source = binance_get("/api/v3/ticker/24hr", timeout=25)
    raw = r.json()
    return pd.DataFrame([{
        "symbol": x["symbol"], "price": float(x["lastPrice"]),
        "change_24h": float(x["priceChangePercent"]),
        "high_24h": float(x["highPrice"]), "low_24h": float(x["lowPrice"]),
        "quote_volume": float(x["quoteVolume"]), "trades_24h": int(x["count"])
    } for x in raw if x.get("symbol", "").endswith("USDT")])


@st.cache_data(ttl=300, show_spinner=False)
def get_klines(symbol, interval="1h", limit=220):
    r, _source = binance_get("/api/v3/klines", params={"symbol": symbol, "interval": interval, "limit": limit}, timeout=20)
    raw = r.json()
    cols = ["open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume", "trades", "taker_buy_base", "taker_buy_quote", "ignore"]
    df = pd.DataFrame(raw, columns=cols)
    for c in ["open", "high", "low", "close", "volume", "quote_volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["open_time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    df["close_time"] = pd.to_datetime(df["close_time"], unit="ms", utc=True)
    return df


def indicators(df):
    d = df.copy()
    delta = d["close"].diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    rs = gain / loss.replace(0, np.nan)
    d["rsi"] = 100 - (100 / (1 + rs))
    ema12 = d["close"].ewm(span=12, adjust=False).mean()
    ema26 = d["close"].ewm(span=26, adjust=False).mean()
    d["macd"] = ema12 - ema26
    d["macd_signal"] = d["macd"].ewm(span=9, adjust=False).mean()
    d["macd_hist"] = d["macd"] - d["macd_signal"]
    d["ema20"] = d["close"].ewm(span=20, adjust=False).mean()
    d["ema50"] = d["close"].ewm(span=50, adjust=False).mean()
    prev_close = d["close"].shift(1)
    tr = pd.concat([(d["high"]-d["low"]), (d["high"]-prev_close).abs(), (d["low"]-prev_close).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(14).mean()
    d["volume_avg20"] = d["quote_volume"].rolling(20).mean()
    d["volume_ratio"] = d["quote_volume"] / d["volume_avg20"].replace(0, np.nan)
    return d


def analyze_symbol(symbol, ticker_row, interval="1h"):
    d = indicators(get_klines(symbol, interval=interval))
    # Exclude the currently forming candle from all signal calculations.
    closed = d.iloc[:-1].copy()
    if len(closed) < 60:
        raise ValueError("Yeterli kapanmış mum verisi yok")
    last = closed.iloc[-1]
    price = float(ticker_row.price)
    atr = float(last.atr) if pd.notna(last.atr) else np.nan
    support = float(closed["low"].tail(48).min())
    resistance = float(closed["high"].tail(48).max())
    rsi = float(last.rsi) if pd.notna(last.rsi) else np.nan
    hist = float(last.macd_hist) if pd.notna(last.macd_hist) else np.nan
    vr = float(last.volume_ratio) if pd.notna(last.volume_ratio) else np.nan
    trend_up = bool(last.ema20 > last.ema50 and last.close > last.ema20)
    trend_down = bool(last.ema20 < last.ema50 and last.close < last.ema20)
    near_support = bool(np.isfinite(atr) and atr > 0 and support <= price <= support + 0.8 * atr)
    macd_positive = bool(np.isfinite(hist) and hist > 0)
    volume_ok = bool(np.isfinite(vr) and vr >= 1.0)

    entry_low = entry_high = target1 = target2 = stop = rr1 = rr2 = np.nan
    status = "BEKLE"
    reason = "Teknik koşullar aynı anda yeterli değil."
    if np.isfinite(atr) and atr > 0:
        entry_low = support
        entry_high = support + 0.5 * atr
        entry_mid = (entry_low + entry_high) / 2
        stop = support - 0.8 * atr
        risk = entry_mid - stop
        target1 = entry_mid + 1.5 * risk
        target2 = entry_mid + 2.5 * risk
        rr1 = (target1-entry_mid)/risk if risk > 0 else np.nan
        rr2 = (target2-entry_mid)/risk if risk > 0 else np.nan
        if trend_down and price < support:
            status, reason = "RİSK/SATIŞ İZLE", "Kısa vadeli trend zayıf ve son 48 mum desteği altında kapanış var."
        elif trend_up and near_support and 40 <= rsi <= 65 and macd_positive and volume_ok and price <= entry_high:
            status, reason = "ALIM İZLE", "Yükselen trend, destek bölgesi, pozitif MACD ve hacim teyidi birlikte oluştu."
        elif rsi < 30 and trend_down:
            status, reason = "RİSK/SATIŞ İZLE", "Aşırı satım bölgesi tek başına dönüş teyidi değildir; trend aşağı."
    return {
        "symbol": symbol, "price": price, "change_24h": float(ticker_row.change_24h),
        "quote_volume": float(ticker_row.quote_volume), "rsi": rsi, "macd_hist": hist,
        "volume_ratio": vr, "trend": "YÜKSELİŞ" if trend_up else ("DÜŞÜŞ" if trend_down else "YATAY/KARMAŞIK"),
        "support": support, "resistance": resistance, "entry_low": entry_low,
        "entry_high": entry_high, "target1": target1, "target2": target2,
        "stop": stop, "rr1": rr1, "rr2": rr2, "status": status, "reason": reason,
        "last_candle": last.close_time, "chart": d
    }


def fmt_price(v):
    if v is None or not np.isfinite(v):
        return "—"
    if abs(v) >= 1000: return f"{v:,.2f}"
    if abs(v) >= 1: return f"{v:,.4f}"
    return f"{v:.7f}".rstrip("0").rstrip(".")


def status_badge(status):
    if status == "ALIM İZLE": return "🟢 ALIM İZLE"
    if status == "RİSK/SATIŞ İZLE": return "🔴 RİSK/SATIŞ İZLE"
    return "🟡 BEKLE"


def make_chart(df, symbol):
    d = df.tail(120).copy()
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=.045,
                        row_heights=[.58, .18, .24], subplot_titles=(f"{symbol} · 1 saatlik mum", "Hacim", "RSI / MACD histogram"))
    fig.add_trace(go.Candlestick(x=d.open_time, open=d.open, high=d.high, low=d.low, close=d.close, name="Fiyat"), row=1, col=1)
    fig.add_trace(go.Scatter(x=d.open_time, y=d.ema20, name="EMA 20", line=dict(color="#38bdf8", width=1.3)), row=1, col=1)
    fig.add_trace(go.Scatter(x=d.open_time, y=d.ema50, name="EMA 50", line=dict(color="#f59e0b", width=1.3)), row=1, col=1)
    fig.add_trace(go.Bar(x=d.open_time, y=d.quote_volume, name="Hacim", marker_color="#3b82f6"), row=2, col=1)
    fig.add_trace(go.Scatter(x=d.open_time, y=d.rsi, name="RSI 14", line=dict(color="#a78bfa", width=1.5)), row=3, col=1)
    fig.add_trace(go.Bar(x=d.open_time, y=d.macd_hist, name="MACD histogram", marker_color="#14b8a6", opacity=.55), row=3, col=1)
    fig.add_hline(y=70, line_dash="dot", line_color="#ef4444", row=3, col=1)
    fig.add_hline(y=30, line_dash="dot", line_color="#22c55e", row=3, col=1)
    fig.update_layout(height=760, template="plotly_dark", paper_bgcolor="#0d192b", plot_bgcolor="#0d192b",
                      margin=dict(l=10,r=10,t=55,b=10), legend=dict(orientation="h", y=1.02), xaxis_rangeslider_visible=False)
    fig.update_yaxes(gridcolor="#20334e")
    return fig


db_init()

with st.sidebar:
    st.markdown("## 📈 Borsa Intelligence")
    st.caption("PREMIUM MARKET TERMINAL")
    page = st.radio("MENÜ", ["Genel Bakış", "Tüm Binance Tarayıcı", "Alım Fırsatları", "Teknik Analiz", "Sanal Portföy", "BIST Tarayıcı", "Analiz Geçmişi"], label_visibility="collapsed")
    st.divider()
    st.markdown("**Piyasa ayarları**")
    interval = st.selectbox("Analiz zaman dilimi", ["1h", "4h", "1d"], index=0)
    deep_limit = st.slider("Detaylı teknik analiz adayı", 10, 60, 30, 5)
    st.caption("Tüm USDT Spot pariteleri fiyat/hacim taramasına alınır. Ayrıntılı mum analizi, likiditesi en yüksek seçili adaylarda yapılır.")
    st.divider()
    st.caption(f"Sürüm {APP_VERSION} · Gerçek emir gönderimi kapalı")

st.markdown("""
<div class="bi-hero">
  <div class="bi-kicker">MARKET INTELLIGENCE · PROFESSIONAL TERMINAL</div>
  <div class="bi-title">📈 BORSA INTELLIGENCE</div>
  <div class="bi-sub">Tüm Binance USDT Spot pariteleri · Teknik analiz · Fırsat ve risk yönetimi</div>
  <div style="margin-top:12px"><span class="bi-pill">● PİYASA TAKİBİ</span></div>
</div>
""", unsafe_allow_html=True)

if "scan_df" not in st.session_state: st.session_state.scan_df = None
if "analysis_df" not in st.session_state: st.session_state.analysis_df = None
if "analysis_details" not in st.session_state: st.session_state.analysis_details = {}

col_scan, col_refresh, col_stamp = st.columns([1.3, 1.1, 2.6])
with col_scan:
    run_scan = st.button("🔎 TÜM PİYASAYI TARA", use_container_width=True, type="primary")
with col_refresh:
    refresh = st.button("↻ Veriyi yenile", use_container_width=True)
with col_stamp:
    st.markdown(f"<div class='bi-note'>Türkiye saati: {datetime.now().astimezone().strftime('%d.%m.%Y %H:%M:%S')} · Veri kaynağı: Binance Spot public API</div>", unsafe_allow_html=True)
if refresh:
    get_exchange_symbols.clear(); get_all_24h_tickers.clear(); get_klines.clear()
    st.session_state.scan_df = None; st.session_state.analysis_df = None; st.session_state.analysis_details = {}
    st.rerun()

if run_scan:
    try:
        with st.spinner("Binance Spot piyasası taranıyor; tüm USDT pariteleri listeleniyor..."):
            tradable = get_exchange_symbols()
            tickers = get_all_24h_tickers()
            tickers = tickers[tickers.symbol.isin(tradable)].copy()
            tickers = tickers.sort_values("quote_volume", ascending=False).reset_index(drop=True)
            st.session_state.scan_df = tickers
        candidates = tickers.head(deep_limit)
        details = {}
        errors = []
        progress = st.progress(0, text="Likiditesi yüksek paritelerin 1 saatlik mumları inceleniyor...")
        for i, row in enumerate(candidates.itertuples(index=False), start=1):
            try:
                details[row.symbol] = analyze_symbol(row.symbol, row, interval=interval)
            except Exception as exc:
                errors.append(f"{row.symbol}: {str(exc)[:100]}")
            progress.progress(i / max(len(candidates),1), text=f"Teknik analiz: {i}/{len(candidates)}")
            time.sleep(0.04)
        progress.empty()
        st.session_state.analysis_details = details
        if details:
            summary = pd.DataFrame([{k:v for k,v in x.items() if k != "chart"} for x in details.values()])
            st.session_state.analysis_df = summary
            save_snapshot(summary)
        else:
            st.session_state.analysis_df = pd.DataFrame()
        st.session_state.scan_time = datetime.now(timezone.utc)
        st.session_state.scan_errors = errors
    except Exception as exc:
        st.error(f"Binance verisi alınamadı: {exc}")
        st.info("Ağ erişimini kontrol edin. Uygulama veri doğrulanamadığında sinyal üretmez.")

scan = st.session_state.scan_df
analysis = st.session_state.analysis_df

if page == "Genel Bakış":
    st.markdown("<div class='bi-section'>PİYASA KONTROL MERKEZİ</div>", unsafe_allow_html=True)
    if scan is None:
        st.info("Canlı piyasa özeti için önce 'TÜM PİYASAYI TARA' düğmesine basın. Tarama yapılmadan fiyat veya sinyal uydurulmaz.")
    else:
        signals = analysis if analysis is not None else pd.DataFrame()
        buy_count = int((signals.status == "ALIM İZLE").sum()) if not signals.empty else 0
        risk_count = int((signals.status == "RİSK/SATIŞ İZLE").sum()) if not signals.empty else 0
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("TARANAN USDT PARİTESİ", f"{len(scan):,}")
        c2.metric("TEKNİK ANALİZ", f"{len(signals):,}")
        c3.metric("ALIM İZLEME", buy_count)
        c4.metric("RİSK UYARISI", risk_count)
        st.caption(f"Son tarama: {st.session_state.get('scan_time', datetime.now(timezone.utc)).astimezone().strftime('%d.%m.%Y %H:%M:%S %Z')} · Binance Spot public REST API · Ayrıntılı göstergeler son kapanmış mumlardan hesaplanır.")
        if not signals.empty:
            buy = signals[signals.status == "ALIM İZLE"].copy()
            risk = signals[signals.status == "RİSK/SATIŞ İZLE"].copy()
            left,right = st.columns(2)
            with left:
                st.markdown("#### 🟢 Alım izleme fırsatları")
                if buy.empty: st.caption("Bu taramada tüm alım koşulları aynı anda oluşmadı.")
                else: st.dataframe(buy[["symbol","price","change_24h","rsi","support","target1","target2","stop"]].rename(columns={"symbol":"Parite","price":"Fiyat","change_24h":"24s %","rsi":"RSI","support":"Destek","target1":"Hedef 1","target2":"Hedef 2","stop":"Stop"}), use_container_width=True, hide_index=True)
            with right:
                st.markdown("#### 🔴 Risk / satış izleme")
                if risk.empty: st.caption("Risk/satış izleme koşulu oluşan aday yok.")
                else: st.dataframe(risk[["symbol","price","change_24h","rsi","support","resistance"]].rename(columns={"symbol":"Parite","price":"Fiyat","change_24h":"24s %","rsi":"RSI","support":"Destek","resistance":"Direnç"}), use_container_width=True, hide_index=True)
        st.markdown("#### 📊 Piyasa hacmine göre ilk 15")
        st.dataframe(scan.head(15).rename(columns={"symbol":"Parite","price":"Fiyat","change_24h":"24s %","quote_volume":"24s hacim (USDT)","high_24h":"24s zirve","low_24h":"24s dip","trades_24h":"İşlem sayısı"})[["Parite","Fiyat","24s %","24s hacim (USDT)","24s zirve","24s dip","İşlem sayısı"]], use_container_width=True, hide_index=True)
        if st.session_state.analysis_details:
            chart_symbol = st.selectbox("Ana ekranda görüntülenecek canlı grafik", list(st.session_state.analysis_details.keys()), key="overview_chart_symbol")
            st.plotly_chart(make_chart(st.session_state.analysis_details[chart_symbol]["chart"], chart_symbol), use_container_width=True)

elif page == "Tüm Binance Tarayıcı":
    st.subheader("Tüm Binance USDT Spot pariteleri")
    if scan is None: st.info("Tarama henüz yapılmadı. Üstteki tarama düğmesini kullanın.")
    else:
        q = st.text_input("Parite ara", placeholder="Örn. BTCUSDT")
        filtered = scan[scan.symbol.str.contains(q.upper(), na=False)] if q else scan
        st.caption(f"Listelenen işlem gören USDT Spot paritesi: {len(filtered):,} · Sıralama: 24 saatlik USDT hacmi")
        st.dataframe(filtered.rename(columns={"symbol":"Parite","price":"Son fiyat","change_24h":"24s değişim %","high_24h":"24s yüksek","low_24h":"24s düşük","quote_volume":"24s hacim USDT","trades_24h":"İşlem sayısı"})[["Parite","Son fiyat","24s değişim %","24s yüksek","24s düşük","24s hacim USDT","İşlem sayısı"]], use_container_width=True, hide_index=True, height=620)
        st.download_button("Tarama listesini CSV indir", filtered.to_csv(index=False).encode("utf-8-sig"), "binance_usdt_tarama.csv", "text/csv")

elif page == "Alım Fırsatları":
    st.subheader("🟢 Alım izleme fırsatları")
    if analysis is None or analysis.empty:
        st.info("Henüz teknik tarama yok. Önce 'TÜM PİYASAYI TARA' düğmesine basın.")
    else:
        buys = analysis[analysis.status == "ALIM İZLE"].sort_values("volume_ratio", ascending=False)
        if buys.empty:
            st.success("Son taramada ALIM İZLE koşullarının tamamını karşılayan aday bulunmadı.")
        else:
            st.caption("Liste yalnızca taranan detaylı adayları içerir. Sinyaller koşulludur; emir önerisi veya kazanç garantisi değildir.")
            st.dataframe(buys[["symbol","price","change_24h","trend","rsi","macd_hist","volume_ratio","entry_low","entry_high","target1","target2","stop","rr1","rr2"]].rename(columns={"symbol":"Parite","price":"Fiyat","change_24h":"24s %","trend":"Trend","rsi":"RSI","macd_hist":"MACD hist.","volume_ratio":"Hacim/Ort.","entry_low":"Alım alt","entry_high":"Alım üst","target1":"Hedef 1","target2":"Hedef 2","stop":"Stop","rr1":"R/K 1","rr2":"R/K 2"}), use_container_width=True, hide_index=True)

elif page == "Sanal Portföy":
    st.subheader("🧪 Sanal portföy · Gerçek emir gönderilmez")
    with sqlite3.connect(DB) as con:
        positions = pd.read_sql_query("SELECT * FROM paper_positions ORDER BY id DESC", con)
    if scan is None:
        st.info("Sanal pozisyon açmadan önce fiyatları güncellemek için piyasa taraması yapın.")
    else:
        symbols = scan.symbol.tolist()
        with st.form("paper_open_form"):
            st.markdown("#### Sanal pozisyon aç")
            a,b,c = st.columns(3)
            sym = a.selectbox("Parite", symbols)
            entry = b.number_input("Giriş fiyatı", min_value=0.0000001, value=float(scan.loc[scan.symbol == sym, "price"].iloc[0]), format="%.8f")
            qty = c.number_input("Miktar", min_value=0.0000001, value=1.0, format="%.6f")
            d,e,f = st.columns(3)
            t1 = d.number_input("Hedef 1", min_value=0.0, value=0.0, format="%.8f")
            t2 = e.number_input("Hedef 2", min_value=0.0, value=0.0, format="%.8f")
            sl = f.number_input("Stop", min_value=0.0, value=0.0, format="%.8f")
            submitted = st.form_submit_button("Sanal pozisyonu kaydet", type="primary")
            if submitted:
                with sqlite3.connect(DB) as con:
                    con.execute("INSERT INTO paper_positions(created_at,symbol,entry,quantity,target1,target2,stop,status) VALUES(?,?,?,?,?,?,?,'AÇIK')", (datetime.now(timezone.utc).isoformat(timespec="seconds"), sym, entry, qty, t1 or None, t2 or None, sl or None))
                st.success("Sanal pozisyon kaydedildi.")
                st.rerun()
    if not positions.empty:
        st.markdown("#### Pozisyon geçmişi")
        if scan is not None:
            price_map = dict(zip(scan.symbol, scan.price))
            positions["Son tarama fiyatı"] = positions.symbol.map(price_map)
            positions["Açık P/L (USDT)"] = ((positions["Son tarama fiyatı"] - positions.entry) * positions.quantity).where(positions.status == "AÇIK")
        st.dataframe(positions, use_container_width=True, hide_index=True)
        open_ids = positions.loc[positions.status == "AÇIK", "id"].tolist()
        if open_ids and scan is not None:
            close_id = st.selectbox("Kapatılacak sanal pozisyon ID", open_ids)
            close_row = positions[positions.id == close_id].iloc[0]
            close_price = st.number_input("Çıkış fiyatı", min_value=0.0000001, value=float(price_map.get(close_row.symbol, close_row.entry)), format="%.8f")
            if st.button("Sanal pozisyonu kapat"):
                with sqlite3.connect(DB) as con:
                    con.execute("UPDATE paper_positions SET status='KAPALI', closed_at=?, exit_price=? WHERE id=?", (datetime.now(timezone.utc).isoformat(timespec="seconds"), close_price, int(close_id)))
                st.success("Sanal pozisyon kapatıldı.")
                st.rerun()
    else:
        st.caption("Henüz sanal pozisyon kaydı yok.")

elif page == "Teknik Analiz":
    st.subheader("Detaylı teknik analiz")
    details = st.session_state.analysis_details
    if not details: st.info("Önce tüm piyasayı tarayın. Teknik analiz, hacmi en yüksek seçili adaylarda hazırlanır.")
    else:
        symbol = st.selectbox("Analiz edilecek parite", list(details.keys()))
        a = details[symbol]
        status = a["status"]
        if status == "ALIM İZLE": st.success(status_badge(status))
        elif status == "RİSK/SATIŞ İZLE": st.error(status_badge(status))
        else: st.warning(status_badge(status))
        st.caption(a["reason"])
        p1,p2,p3,p4 = st.columns(4)
        p1.metric("Son fiyat", fmt_price(a["price"]))
        p2.metric("24 saat", f"{a['change_24h']:+.2f}%")
        p3.metric("RSI (14)", f"{a['rsi']:.1f}" if np.isfinite(a["rsi"]) else "—")
        p4.metric("Hacim / 20 mum ort.", f"{a['volume_ratio']:.2f}x" if np.isfinite(a["volume_ratio"]) else "—")
        st.plotly_chart(make_chart(a["chart"], symbol), use_container_width=True)
        st.markdown("#### Seviyeler ve koşullu senaryolar")
        s1,s2,s3 = st.columns(3)
        s1.metric("Destek (son 48 kapanmış mum)", fmt_price(a["support"]))
        s2.metric("Direnç (son 48 kapanmış mum)", fmt_price(a["resistance"]))
        s3.metric("MACD histogram", f"{a['macd_hist']:.6f}" if np.isfinite(a["macd_hist"]) else "—")
        lv = pd.DataFrame([
            ["Olası alım bölgesi", fmt_price(a["entry_low"]), fmt_price(a["entry_high"])],
            ["Kâr hedefi 1", fmt_price(a["target1"]), f"Risk/getiri {a['rr1']:.2f}" if np.isfinite(a["rr1"]) else "—"],
            ["Kâr hedefi 2", fmt_price(a["target2"]), f"Risk/getiri {a['rr2']:.2f}" if np.isfinite(a["rr2"]) else "—"],
            ["Stop", fmt_price(a["stop"]), "Senaryo geçersizleşme seviyesi"]
        ], columns=["Seviye", "Fiyat", "Açıklama"])
        st.dataframe(lv, use_container_width=True, hide_index=True)
        st.caption(f"Mum kaynağı: Binance Spot Klines · Son kullanılan kapanmış mum: {a['last_candle'].strftime('%d.%m.%Y %H:%M UTC')} · Destek/direnç son 48 kapanmış mumun en düşük/en yüksek değeridir. Hedefler ATR tabanlı koşullu senaryolardır; başarı olasılığı değildir.")

elif page == "BIST Tarayıcı":
    st.subheader("BIST hisse tarayıcısı")
    st.warning("BIST için lisanslı ve doğrulanmış canlı veri sağlayıcısı henüz bağlanmadı. Bu nedenle gerçek fiyat, teknik gösterge, alım bölgesi, hedef, stop veya AL/SAT sinyali gösterilmiyor.")
    st.info("BIST modülü hazır bir ekran olarak bulunur; veri sağlayıcısı ve lisans/API erişimi tanımlandığında gerçek hisse taraması etkinleştirilecektir.")
    st.markdown("**Gerekli sonraki adım:** Borsa İstanbul verisini lisanslı olarak sunan bir veri sağlayıcısı seçmek ve API/terminal erişimini yapılandırmak. Sağlayıcı bilgileri olmadan örnek değerler canlı veri gibi kullanılmayacak.")

else:
    st.subheader("Analiz geçmişi")
    with sqlite3.connect(DB) as con:
        hist = pd.read_sql_query("SELECT * FROM scan_snapshots ORDER BY id DESC LIMIT 1000", con)
    if hist.empty: st.info("Henüz kaydedilmiş tarama yok. İlk piyasa taramasını çalıştırın.")
    else:
        st.caption("Not: Streamlit Cloud yerel dosya sistemi kalıcı depolama garantisi vermez. Kalıcı analiz geçmişi ve sanal portföy için sonraki aşamada harici veritabanı bağlanmalıdır.")
        st.dataframe(hist, use_container_width=True, hide_index=True, height=600)

st.divider()
st.markdown("<div class='bi-note'>Veri: Binance Spot public REST API · BIST: lisanslı veri bağlantısı bekleniyor · Bu uygulama analiz ve izleme içindir; gerçek emir göndermez. Teknik seviyeler geçmiş mumlardan türetilir, yatırım sonucu garanti etmez.</div>", unsafe_allow_html=True)

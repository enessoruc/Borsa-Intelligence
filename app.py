import streamlit as st
import pandas as pd
import requests
import sqlite3
from pathlib import Path
from datetime import datetime
import time

ROOT = Path(__file__).parent
DB = ROOT / "data" / "borsa_demo.db"
DB.parent.mkdir(parents=True, exist_ok=True)
st.set_page_config(page_title="Borsa Intelligence", page_icon="📈", layout="wide")

st.markdown("""
<style>
.stApp {background:#0b1220;color:#e8eef8}
[data-testid="stMetric"] {background:#121e31;border:1px solid #253650;padding:14px;border-radius:13px}
section[data-testid="stSidebar"] {background:#101a2b}
div.stButton>button {border-radius:9px}
</style>
""", unsafe_allow_html=True)

def db_init():
    with sqlite3.connect(DB) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS watch(
        market TEXT, symbol TEXT, PRIMARY KEY(market,symbol))""")
        c.execute("""CREATE TABLE IF NOT EXISTS virtual_orders(
        id INTEGER PRIMARY KEY, created TEXT, market TEXT, symbol TEXT,
        entry REAL, target1 REAL, target2 REAL, stop REAL, qty REAL, status TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS snapshots(
        created TEXT, market TEXT, symbol TEXT, price REAL, change24 REAL, note TEXT)""")
        c.executemany("INSERT OR IGNORE INTO watch VALUES(?,?)",[
            ("BINANCE","BTCUSDT"),("BINANCE","ETHUSDT"),("BINANCE","SOLUSDT"),
            ("BIST","THYAO"),("BIST","ASELS"),("BIST","TUPRS")])

def watchlist():
    with sqlite3.connect(DB) as c:
        return pd.read_sql_query("SELECT * FROM watch ORDER BY market,symbol",c)

def add(m,s):
    with sqlite3.connect(DB) as c: c.execute("INSERT OR IGNORE INTO watch VALUES(?,?)",(m,s.upper()))

def delete(m,s):
    with sqlite3.connect(DB) as c: c.execute("DELETE FROM watch WHERE market=? AND symbol=?",(m,s))

@st.cache_data(ttl=20)
def binance(symbol):
    r=requests.get("https://api.binance.com/api/v3/ticker/24hr",params={"symbol":symbol},timeout=8)
    r.raise_for_status(); d=r.json()
    return {"price":float(d["lastPrice"]),"change":float(d["priceChangePercent"]),
            "high":float(d["highPrice"]),"low":float(d["lowPrice"]),
            "volume":float(d["quoteVolume"])}

def fmt(v,n=2):
    if v is None: return "—"
    return f"{v:,.{n}f}"

db_init()
st.title("📈 BORSA INTELLIGENCE")
st.caption("Kişisel piyasa takip ve analiz terminali · Demo sürüm")
st.warning("DEMO: Binance herkese açık piyasa verisi kullanılır. BIST ekranı örnek/bağlantı bekleyen durumdadır; gerçek BIST fiyatı değildir. Bu uygulama gerçek emir göndermez.")

w=watchlist()
a,b,c,d=st.columns(4)
a.metric("Takip edilen varlık",len(w))
b.metric("Piyasa", "BIST + Binance")
c.metric("Fiyat önbelleği","20 saniye")
d.metric("Analiz döngüsü","Saatlik hedef")

tabs=st.tabs(["Genel Bakış","Varlık Analizi","Sanal Emirler","Takip Listesi","Analiz Geçmişi"])
with tabs[0]:
    st.subheader("Piyasa panosu")
    rows=[]
    for x in w.itertuples():
        if x.market=="BINANCE":
            try:
                z=binance(x.symbol)
                rows.append({"Piyasa":"Binance","Varlık":x.symbol,"Fiyat":z["price"],"24s %":z["change"],
                             "24s Dip":z["low"],"24s Zirve":z["high"],"Veri":"CANLI"})
            except Exception:
                rows.append({"Piyasa":"Binance","Varlık":x.symbol,"Fiyat":None,"24s %":None,"24s Dip":None,"24s Zirve":None,"Veri":"Bağlantı hatası"})
        else:
            rows.append({"Piyasa":"BIST","Varlık":x.symbol,"Fiyat":None,"24s %":None,"24s Dip":None,"24s Zirve":None,"Veri":"Veri sağlayıcısı bağlanacak"})
    st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
    st.caption("Binance fiyatları herkese açık API'den gelir. BIST için lisanslı veri sağlayıcısı seçilmelidir.")
    st.subheader("Sinyal mantığı")
    x1,x2,x3=st.columns(3)
    x1.success("AL / ALIM İZLE\n\nTeknik teyit + uygun risk/getiri")
    x2.warning("BEKLE\n\nTrend veya kırılım teyidi yok")
    x3.error("RİSK / SATIŞ İZLE\n\nDestek kaybı veya stop senaryosu")

with tabs[1]:
    st.subheader("Detaylı varlık analizi")
    opts=[f"{r.market} · {r.symbol}" for r in w.itertuples()]
    choice=st.selectbox("Varlık seç",opts)
    market,symbol=choice.split(" · ")
    if market=="Binance":
        try:
            z=binance(symbol)
            q1,q2,q3,q4=st.columns(4)
            q1.metric("Son fiyat",fmt(z["price"],4))
            q2.metric("24 saat",f"{z['change']:+.2f}%")
            q3.metric("24s en düşük",fmt(z["low"],4))
            q4.metric("24s en yüksek",fmt(z["high"],4))
            st.info("Demo analiz: Teknik göstergeler, çoklu zaman dilimi ve geçmiş test modülü sonraki geliştirme aşamasında bağlanacak. Bu ekranda henüz AL/SAT tavsiyesi üretilmez.")
        except Exception as e: st.error(f"Fiyat alınamadı: {e}")
    else:
        st.warning("BIST fiyat verisi henüz bağlı değil. Gerçek fiyat gelmeden hedef, stop veya getiri yüzdesi hesaplanmaz.")
    st.markdown("**Analiz kartında hedeflenen alanlar**")
    st.dataframe(pd.DataFrame([
        ["Alım bölgesi","Veri ve teknik teyit sonrası"],
        ["Hedef 1 / Hedef 2","Direnç ve risk/getiri hesabı"],
        ["Stop seviyesi","Destek ve volatiliteye göre"],
        ["Yukarı senaryo","Olasılık değil, koşullu senaryo"],
        ["Aşağı senaryo","Olası geri çekilme ve geçersizleşme"],
    ],columns=["Başlık","Yöntem"]),hide_index=True,use_container_width=True)

with tabs[2]:
    st.subheader("Sanal emir defteri")
    st.caption("Gerçek borsaya emir gönderilmez.")
    with st.form("order"):
        m=st.selectbox("Piyasa",["BIST","BINANCE"])
        s=st.text_input("Sembol",placeholder="THYAO / BTCUSDT").upper()
        e=st.number_input("Planlanan giriş fiyatı",min_value=0.0,format="%.6f")
        t1=st.number_input("Hedef 1",min_value=0.0,format="%.6f")
        t2=st.number_input("Hedef 2",min_value=0.0,format="%.6f")
        stop=st.number_input("Stop seviyesi",min_value=0.0,format="%.6f")
        qty=st.number_input("Miktar",min_value=0.0,format="%.6f")
        ok=st.form_submit_button("Sanal emri kaydet")
        if ok and s and e>0 and qty>0:
            with sqlite3.connect(DB) as con:
                con.execute("INSERT INTO virtual_orders(created,market,symbol,entry,target1,target2,stop,qty,status) VALUES(?,?,?,?,?,?,?,?,?)",
                (datetime.now().isoformat(timespec="seconds"),m,s,e,t1,t2,stop,qty,"İZLEMEDE"))
            st.success("Sanal emir kaydedildi.")
    with sqlite3.connect(DB) as con:
        od=pd.read_sql_query("SELECT * FROM virtual_orders ORDER BY id DESC",con)
    st.dataframe(od,use_container_width=True,hide_index=True)

with tabs[3]:
    st.subheader("Takip listesi")
    with st.form("watchadd"):
        m=st.selectbox("Piyasa",["BIST","BINANCE"],key="wm")
        s=st.text_input("Sembol",key="ws")
        ok=st.form_submit_button("Ekle")
        if ok and s.strip(): add(m,s.strip()); st.rerun()
    st.dataframe(w,use_container_width=True,hide_index=True)
    if len(w):
        v=st.selectbox("Silinecek varlık",[f"{r.market} · {r.symbol}" for r in w.itertuples()])
        if st.button("Listeden çıkar"):
            m,s=v.split(" · "); delete(m,s); st.rerun()

with tabs[4]:
    st.subheader("Analiz geçmişi")
    with sqlite3.connect(DB) as con:
        h=pd.read_sql_query("SELECT * FROM snapshots ORDER BY created DESC LIMIT 200",con)
    if h.empty: st.info("Henüz saatlik analiz kaydı yok.")
    else: st.dataframe(h,use_container_width=True,hide_index=True)

st.divider()
st.caption("Borsa Intelligence Demo · Otomatik tarama, bildirim ve kalıcı bulut veritabanı sonraki kurulum aşamasındadır.")

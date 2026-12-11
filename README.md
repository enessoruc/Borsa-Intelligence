# Borsa Intelligence Premium v2

Python + Streamlit tabanlı piyasa izleme ve teknik analiz terminali.

## Özellikler
- Binance Spot üzerinde işlem gören tüm USDT paritelerini 24 saatlik ticker ile listeleme ve hacme göre sıralama.
- Seçilen en likit adaylarda son kapanmış mumlar üzerinden RSI(14), MACD, EMA20/50, ATR, hacim oranı, destek/direnç ve koşullu hedef/stop senaryoları.
- Premium lacivert arayüz, gerçek tarama verisiyle ana ekran metrikleri ve mum/hacim/RSI/MACD grafikleri.
- Alım fırsatları ekranı, BIST veri bağlantı durumu, sanal portföy ve analiz geçmişi.
- Gerçek emir gönderimi yoktur.

## Kurulum
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Community Cloud
- Repository: `enessoruc/Borsa-Intelligence`
- Branch: `main`
- Main file: `app.py`

## Veri ve sınırlamalar
- Binance Spot herkese açık REST API kullanılır. Tüm USDT Spot pariteleri fiyat/hacim listesine alınır; API sınırları nedeniyle ayrıntılı mum analizi yalnızca ayarlarda seçilen en likit 10–60 adayda yapılır.
- Sinyaller son kapanmış mumlardan türetilen kurallı teknik izleme durumlarıdır; yatırım tavsiyesi veya getiri garantisi değildir.
- BIST için lisanslı veri sağlayıcısı bağlanmadığından fiyat veya sinyal üretilmez.
- Tarama kullanıcı tarafından başlatılır; uygulama açık değilken otomatik saatlik tarama veya Telegram bildirimi bu sürümde yoktur.
- SQLite geçmişi Streamlit Cloud yeniden başlatmalarında kalıcı olmayabilir. Kalıcı kullanım için harici veritabanı gerekir.
- Sanal portföy kayıtları gerçek emir değildir.


## v3 API bağlantı düzeltmesi

Genel piyasa verisi için önce Binance'in resmî `data-api.binance.vision` uç noktası denenir. Erişim yoksa resmî alternatif REST alan adları sırayla denenir. Hiçbir uç nokta erişilebilir değilse uygulama sinyal üretmez ve bağlantı hatasını gösterir.

# subflix-Ahmet Alperen Doğan
# SUBFLIX

25.000 kullanıcı verisiyle eğitilmiş **XGBoost** modelini (%74.48 doğruluk) ve **10–20–30 günlük** kademeli bildirim kurallarını birleştiren müşteri kaybı (churn) tahmin servisi.

## Bildirim Kuralları

Sistem, kullanıcının son giriş süresine göre öncelik sırasıyla şu aksiyonları üretir:

* **30+ gün giriş yok (Yüksek Risk):** Abonelik iptal veya dondurma hatırlatması (`CANCEL_OR_PAUSE_REMINDER`)
* **20–29 gün giriş yok (Orta Risk):** Alt pakete geçiş önerisi (`DOWNGRADE_PLAN_SUGGESTION`)
* **10–19 gün giriş yok (Düşük Risk):** Kişiselleştirilmiş içerik önerisi (`CONTENT_RECOMMENDATION`)
* **0–9 gün (Aktif Kullanıcı):** Aylık izleme süresine göre paket önerisi veya bildirim gönderilmez (`NO_NOTIFICATION`)

## Çalıştırma

### Docker ile
```bash
docker build -t subflix-api .
docker run -d -p 8000:8000 --name subflix-container subflix-api
```
Servis çalıştıktan sonra `http://127.0.0.1:8000/docs` adresinden test edilebilir. Kapatmak için:
```bash
docker stop subflix-container && docker rm subflix-container
```

### Yerel Ortamda
```bash
source .venv/bin/activate
python -m unittest discover tests
uvicorn app.main:app --reload
```

## Dosya Yapısı

* `app/main.py` — FastAPI servisi (`/health`, `/predict`)
* `src/notify_rules.py` — 10–20–30 gün bildirim kuralları
* `tests/test_notify_rules.py` — Birim testleri
* `Dockerfile` — Konteyner yapılandırması
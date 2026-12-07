# SUBFLIX

[![CI](https://github.com/mlk202/subflix/actions/workflows/ci.yml/badge.svg)](https://github.com/mlk202/subflix/actions/workflows/ci.yml)

25.000 kullanıcı verisiyle eğitilmiş **XGBoost** modelini (%74.48 doğruluk) ve **10–20–30 günlük** kademeli bildirim kurallarını birleştiren müşteri kaybı (churn) tahmin servisi.

> **Not:** Veri setinde gerçek bir churn etiketi bulunmadığından `is_churn` hedefi, `src/data_prep.py` içinde giriş süresi, izleme süresi, paket ve yaşa dayalı olasılıksal bir formülle üretilir.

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
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m unittest discover tests
uvicorn app.main:app --reload
```

### Modeli Yeniden Eğitmek (DVC)
```bash
dvc repro            # data_prep.py -> train.py
dvc metrics show     # models/metrics.json
python -m src.predict_demo
```
Ham veri (`data/raw/netflix_users.csv`) DVC ile izlenir ve Git'e eklenmez.

## Dosya Yapısı

* `app/main.py` — FastAPI servisi (`/health`, `/predict`)
* `src/data_prep.py` — Veri temizleme ve churn hedefinin üretilmesi
* `src/train.py` — RandomForest / XGBoost karşılaştırması, MLflow kaydı
* `src/notify_rules.py` — 10–20–30 gün bildirim kuralları
* `src/predict_demo.py` — Örnek kullanıcılarla tahmin denemesi
* `models/churn_model.joblib` — Serviste kullanılan kazanan model
* `tests/` — Bildirim kuralı ve API testleri
* `dvc.yaml` — Veri hazırlama ve eğitim pipeline'ı
* `requirements.txt` / `requirements-dev.txt` — Servis ve geliştirme bağımlılıkları
* `Dockerfile`, `.dockerignore` — Konteyner yapılandırması
* `.github/workflows/ci.yml` — Her push/PR'da testler ve Docker kontrolü

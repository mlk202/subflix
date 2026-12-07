# SUBFLIX

[![CI](https://github.com/mlk202/subflix/actions/workflows/ci.yml/badge.svg)](https://github.com/mlk202/subflix/actions/workflows/ci.yml)

25.000 kullanıcı verisiyle eğitilmiş **XGBoost** modelini (%74.48 doğruluk) ve **10–20–30 günlük** kademeli bildirim kurallarını birleştiren müşteri kaybı (churn) tahmin servisi.

> **Not:** Veri setinde gerçek bir churn etiketi bulunmadığından `is_churn` hedefi, `src/data_prep.py` içinde giriş süresi, izleme süresi, paket ve yaşa dayalı olasılıksal bir formülle üretilir.

## Bildirim Kuralları

Sistem, kullanıcının son giriş süresine göre öncelik sırasıyla şu aksiyonları üretir:

* **30+ gün giriş yok (Yüksek Risk):** Abonelik iptal veya dondurma hatırlatması (`CANCEL_OR_PAUSE_REMINDER`)
* **20–29 gün giriş yok (Orta Risk):** Alt pakete geçiş önerisi (`DOWNGRADE_PLAN_SUGGESTION`)
* **10–19 gün giriş yok (Düşük Risk):** Kişiselleştirilmiş içerik önerisi (`CONTENT_RECOMMENDATION`)
* **0–9 gün (Aktif Kullanıcı):** Aylık izleme süresine göre:
  * 4 saat veya altı → Alt pakete geçiş önerisi (`DOWNGRADE_PLAN_SUGGESTION`)
  * 20 saat veya üstü ve Premium değil → Üst pakete geçiş önerisi (`UPGRADE_PLAN_SUGGESTION`)
  * Diğer durumlar → Bildirim gönderilmez (`NO_NOTIFICATION`)

## Nasıl Çalışır

1. `src/data_prep.py` ham veriyi temizler, son girişten bu yana geçen günü ve paket seviyesini hesaplar, churn hedefini üretir.
2. `src/train.py` veriyi %60 eğitim / %30 doğrulama / %10 test olarak böler, RandomForest ve XGBoost'u karşılaştırır, sonuçları MLflow'a kaydeder ve kazananı `models/churn_model.joblib` olarak saklar.
3. `app/main.py` modeli yükler; `/predict` isteğinde churn olasılığını hesaplar ve bildirim kurallarını uygular.

## API Kullanımı

```bash
curl -X POST http://127.0.0.1:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"user_id": 101, "age": 28, "subscription_tier": 2, "monthly_watch_time_hours": 2.0, "days_since_last_login": 32}'
```

Örnek yanıt:

```json
{
  "user_id": 101,
  "subscription_tier": 2,
  "monthly_watch_time_hours": 2.0,
  "days_since_last_login": 32.0,
  "notification_action": "CANCEL_OR_PAUSE_REMINDER",
  "notification_message": "You have not logged in for 30 or more days (high churn risk); you can cancel or pause your subscription.",
  "churn_prediction": 1,
  "churn_probability": 0.6735
}
```

| Alan | Açıklama |
|---|---|
| `age` | 13–120 |
| `subscription_tier` | 1 = Basic, 2 = Standard, 3 = Premium |
| `monthly_watch_time_hours` | Aylık izleme süresi (saat, ≥ 0) |
| `days_since_last_login` | Son girişten bu yana geçen gün (≥ 0) |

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
poetry install                     # veya: pip install -r requirements-dev.txt
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m unittest discover tests
uvicorn app.main:app --reload
```
Commit öncesi otomatik denetim için bir kez `pre-commit install` çalıştırın.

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
* `.github/workflows/ci.yml` — Her push/PR'da lint, testler ve Docker kontrolü

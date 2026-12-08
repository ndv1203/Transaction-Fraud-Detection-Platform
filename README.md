# Transaction Fraud Detection Platform

Dự án phát hiện gian lận giao dịch (Transaction Fraud Detection) kết hợp pipeline tiền xử lý dữ liệu bảng & chuỗi thời gian, huấn luyện/đánh giá mô hình Machine Learning, lưu trữ cơ sở dữ liệu và tích hợp ứng dụng (FastAPI & Dashboard UI).

## Cấu trúc thư mục

```text
Transaction-Fraud-Detection-Platform/
├── configs/                        # File cấu hình chung (YAML)
│   └── config.yaml
├── docs/                           # Tài liệu dự án (kiến trúc, từ điển dữ liệu...)
│   ├── architecture.md
│   └── data_dictionary.md
├── data/                           # Lưu trữ dữ liệu (raw, interim, processed)
│   ├── raw/
│   ├── interim/
│   └── processed/
├── database/                       # Quản lý Cơ sở dữ liệu (lưu giao dịch, kết quả dự đoán, cảnh báo)
│   ├── connection.py
│   ├── models.py
│   ├── repository.py
│   ├── schema.sql
│   └── migrations/
├── preprocessing/                  # Pipeline tiền xử lý dữ liệu & Feature Engineering
│   ├── loader.py
│   ├── cleaner.py
│   ├── splitter.py
│   ├── feature_engineering.py
│   └── pipeline.py
├── src/                            # Modeling, Training, Inference & Evaluation
│   └── fraud_detection/
│       ├── config.py
│       ├── models/
│       ├── training/
│       ├── inference/
│       ├── evaluation/
│       └── utils/
├── app/                            # Ứng dụng tích hợp (FastAPI & UI Dashboard)
│   ├── api/
│   └── ui/
├── notebooks/                      # Jupyter Notebooks khám phá & thử nghiệm
├── models/                         # Lưu trữ model artifacts sau huấn luyện
├── reports/                        # Biểu đồ (figures) và kết quả đánh giá (metrics)
├── scripts/                        # Các script chạy pipeline từ CLI
└── tests/                          # Unit tests
```

## Hướng dẫn Chạy Full-Stack Local (PostgreSQL + FastAPI + React UI)

### 1. Khởi chạy PostgreSQL 16 (3-Tier Schema)
```bash
docker compose up -d postgres
uv sync
uv run python scripts/init_db.py
```

### 2. Khởi chạy Backend FastAPI (`http://localhost:8000`)
```bash
uv run python scripts/run_app.py --reload
```
*(Tài liệu Swagger OpenAPI tự động tại `http://localhost:8000/docs`)*

### 3. Khởi chạy Frontend Dashboard (`http://localhost:5173`)
```bash
cd app/ui
npm ci
npm run dev
```

### 4. Kiểm tra Chất lượng Code & Tests
```bash
uv run ruff check preprocessing src database app scripts tests
uv run pytest -v
npm --prefix app/ui run build
```

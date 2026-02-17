# RTI Mitra — FastAPI Backend

## Setup

```bash
cd backend
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux

pip install -r requirements.txt
cp .env.example .env         # Fill in your API keys
python -m app.main           # or: uvicorn app.main:app --reload --port 8000
```

## API Docs
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Architecture
```
backend/
├── app/
│   ├── main.py              # FastAPI app entrypoint
│   ├── config.py            # Settings & env vars
│   ├── models/              # SQLAlchemy DB models
│   ├── schemas/             # Pydantic request/response schemas
│   ├── services/            # Business logic (AI, PIO, PDF, etc.)
│   ├── routers/             # API route handlers
│   └── utils/               # Helpers (PDF gen, email, etc.)
├── alembic/                 # DB migrations (future)
├── requirements.txt
├── .env.example
└── README.md
```

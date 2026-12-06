# CodeSense

**Explainable AI-assisted code authorship analysis.**

CodeSense estimates whether Python source code resembles human-labelled or AI-labelled training examples. It uses 24 hand-crafted static-analysis features — structural patterns, naming conventions, complexity metrics, and documentation signals — fed into an XGBoost classifier. No code is ever sent to an LLM API.

[![CI](https://github.com/Samearth17/Codesense/actions/workflows/lint-and-test.yml/badge.svg)](https://github.com/Samearth17/Codesense/actions)

## Results

The following are **legacy sample-level benchmark results** for the shipped model.
They do not measure performance on unseen repositories or generators. Human
samples come from selected repositories; AI-labelled samples come from one
instruction dataset. Source and label may be confounded, and label provenance
needs independent review. Scores are model outputs, not proof of authorship.


| Metric | Value |
|---|---|
| **Test AUC** | 0.9939 |
| **CV AUC (mean ± std)** | 0.9940 ± 0.0022 |
| **Features** | 24 |
| **Training samples** | 3,372 |
| **Test samples** | 843 |

<details>
<summary>📊 Model evaluation plots</summary>

### ROC Curve
![ROC Curve](ml/plots/roc_curve.png)

### Confusion Matrix
![Confusion Matrix](ml/plots/confusion_matrix.png)

### Feature Importance
![Feature Importance](ml/plots/feature_importance.png)

### SHAP Summary
![SHAP Summary](ml/plots/shap_summary.png)

</details>

## How It Works

1. **Paste code** — drop a Python file or snippet into the analysis page.
2. **Feature extraction** — CodeSense extracts 24 metrics using AST parsing and [Radon](https://radon.readthedocs.io/) complexity analysis:
   - Docstring ratio, type-annotation ratio, naming patterns
   - Cyclomatic complexity, maintainability index
   - Structural counts (functions, classes, loops, try/except)
   - Formatting signals (blank lines, line length, comment density)
3. **Classification** — An XGBoost model scores the feature vector and returns a probability estimate.
4. **Explainable output** — The response includes the top contributing signals and a full feature breakdown, so results are auditable rather than opaque.

## Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | Next.js 15, TypeScript, Tailwind CSS, Framer Motion |
| **Backend** | FastAPI, Pydantic, Structlog |
| **ML** | XGBoost, Radon, SHAP, scikit-learn |
| **CI** | GitHub Actions (lint + test) |
| **Deployment** | Vercel (frontend) + Render (backend) |

## Repository Layout

```text
codesense/
├── frontend/          # Next.js 15 App Router UI
│   ├── app/(app)/scan # Code analysis page
│   └── components/    # Design system (Badge, MetricCard, etc.)
├── backend/           # FastAPI service
│   └── app/api/       # /scan endpoint, dependencies, schemas
├── ml/                # Independent ML module
│   ├── feature_extractors/  # 24-feature static analysis
│   ├── inference/           # Predictor + FastAPI wrapper
│   ├── training/            # Model training pipeline
│   ├── models/              # Trained XGBoost model (874 KB)
│   └── plots/               # ROC, SHAP, confusion matrix, importance
├── datasets/          # Dataset builder pipeline
├── scripts/           # Automation entry points
├── tests/             # Cross-service tests
├── docker/            # Docker support files
└── .github/           # CI workflows
```

## Quick Start

### Prerequisites

- Python 3.12+, [uv](https://docs.astral.sh/uv/)
- Node.js 22+

### Local Development

```bash
# Clone
git clone https://github.com/Samearth17/Codesense.git
cd Codesense

# Backend
cp backend/.env.example backend/.env
cd backend
uv sync
uv run fastapi dev app/main.py
# → API at http://localhost:8000

# Frontend (new terminal)
cp frontend/.env.example frontend/.env.local
cd frontend
npm install
npm run dev
# → UI at http://localhost:3000
```

Navigate to [localhost:3000/scan](http://localhost:3000/scan), paste Python code, and click **Analyze**.

### Docker Compose

```bash
docker compose up --build
```


## Deployment

### Vercel (Frontend)

1. Create a new Vercel project from the GitHub repository.
2. Set the project root directory to `frontend`.
3. Set the build command to `npm run build` and the output directory to `.next`.
4. Add the environment variable `NEXT_PUBLIC_API_URL` with the deployed Render backend URL, for example `https://codesense-api.onrender.com`.
5. Deploy the project and note the generated Vercel URL.
6. If you use the root `vercel.json`, create a Vercel environment variable named `next-public-api-url` and point it to the same backend URL.

### Render (Backend)

1. Create a new Render Web Service from the GitHub repository.
2. Set the root directory to `backend`.
3. Use Python 3.12+.
4. Build with `uv sync --frozen`.
5. Start with `uv run uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
6. Add the backend environment variables listed below.
7. Confirm model artifacts under `ml/models` are available to the deployed service.

### CORS Configuration

Set `BACKEND_CORS_ORIGINS` to a JSON array containing every allowed frontend origin:

```bash
BACKEND_CORS_ORIGINS=["https://your-vercel-app.vercel.app","https://codesense.example.com"]
```

For local development, include `http://localhost:3000`. Do not use `*` with credentials in production.

### Environment Variables

Frontend (Vercel):

```bash
NEXT_PUBLIC_API_URL=https://codesense-api.onrender.com
NEXT_PUBLIC_APP_NAME=CodeSense
```

Backend (Render):

```bash
APP_NAME=CodeSense API
APP_ENV=production
APP_DEBUG=false
API_V1_PREFIX=/api/v1
BACKEND_CORS_ORIGINS=["https://your-vercel-app.vercel.app"]
LOG_LEVEL=INFO
```

### Health Check

1. Backend: open `https://<render-service>/health` and verify `{"status":"ok","service":"codesense-backend"}`.
2. Frontend: open `https://<vercel-app>/scan`.
3. Paste a small Python function and click **Analyze**.
4. If the frontend cannot reach the backend, verify `NEXT_PUBLIC_API_URL` and `BACKEND_CORS_ORIGINS` match the deployed URLs exactly.

## Troubleshooting

- **Frontend shows API connection errors:** Confirm `NEXT_PUBLIC_API_URL` is set in Vercel and points to the Render service without a trailing `/api/v1`.
- **Browser CORS error:** Add the exact Vercel origin to `BACKEND_CORS_ORIGINS` and redeploy the backend.
- **Backend returns model unavailable:** Confirm `ml/models/codesense_xgb.json` and `ml/models/model_meta.json` are present in the deployed image/service.
- **Validation error for pasted code:** CodeSense currently expects valid Python syntax. Check the line number returned by the API error.
- **Render cold starts:** The model is loaded during FastAPI lifespan startup; the first request after an idle period can still be slower while Render wakes the service.
- **Docker Compose env errors:** Create `frontend/.env` and `backend/.env` from the provided examples before running `docker compose up --build`.

## API

### `POST /api/v1/scan`

```json
{
  "code": "def hello(): ...",
  "filename": "example.py"
}
```

**Response:**

```json
{
  "label": "ai",
  "confidence": 0.87,
  "is_ai": true,
  "top_signals": ["docstring_ratio", "type_annotation_ratio", "maintainability_index"],
  "features": {
    "docstring_ratio": 1.0,
    "type_annotation_ratio": 1.0,
    "maintainability_index": 82.5,
    "avg_identifier_length": 9.3,
    "single_char_var_ratio": 0.02,
    "comment_density": 0.15,
    "blank_line_ratio": 0.18,
    "avg_cyclomatic_complexity": 2.4
  },
  "filename": "example.py"
}
```

### `GET /health`

Returns `{"status": "ok", "service": "codesense-backend"}`.

## Technical Decisions

- **XGBoost over deep learning** — With 24 engineered features and ~4K samples, a gradient-boosted tree provides a compact baseline; no comparison against neural models is established here. The model file is 874 KB (vs. hundreds of MB for transformers).
- **Static analysis only** — All features are extracted deterministically from the AST and Radon metrics. Feature extraction and inference do not call an external LLM; deployment still needs appropriate access and data-handling controls.
- **Explainability first** — SHAP values and top-signal reporting ensure every prediction is auditable. This is a design constraint, not an afterthought.
- **Monorepo with independent ML** — The `ml/` package has its own `pyproject.toml` and can be developed independently of the web stack. The backend imports the predictor at runtime.

## Reproducible evaluation

```bash
cd backend
uv sync --frozen
uv run python ../scripts/extract_features.py
uv run python ../scripts/train_model.py --split source
```

Extraction records each sample's source and a hash of the code actually read.
Training excludes provenance from model features, removes identical content,
rejects conflicting duplicate labels, and keeps source identities out of both
training and validation in source mode. Cross-validation uses only training data.
The current single AI source cannot support source-held-out evaluation: the
command exits with an explanation before fitting or writing artifacts. Collect
multiple independent AI sources before making a generalization claim.

For an explicitly limited, deduplicated sample baseline:

```bash
uv run python ../scripts/train_model.py --split sample
```

Experiment models and metadata go to `models/artifacts/evaluation/`; the shipped
model and legacy plots are not replaced. Reports record split mode, seed,
source lists and limitations. Review a model separately before deploying it.

## Quality Gates

- **Frontend**: ESLint, Prettier, TypeScript strict mode
- **Backend**: Ruff, Pytest, Python 3.12 via uv
- **CI**: GitHub Actions on every push and PR

## License

MIT

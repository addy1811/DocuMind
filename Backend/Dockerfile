# ---------- build stage: compile and install Python packages ----------
FROM python:3.12-slim AS builder
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev build-essential \
    && rm -rf /var/lib/apt/lists/*

# A virtualenv so the whole install moves to the final image in one COPY
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# CPU-only PyTorch first. The default wheel bundles ~2 GB of CUDA libraries a CPU server never uses.
RUN pip install --upgrade pip \
    && pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ---------- final image ----------
FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TOKENIZERS_PARALLELISM=false \
    HF_HOME=/opt/hf

# Download the embedding model now, at build time. Otherwise every fresh container
# downloads it on first start (slow, and fails when there is no internet).
# If you turn RERANK on later, also add: CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
ENV HF_HUB_OFFLINE=1

# Application code (comes after the heavy layers, so code edits rebuild in seconds)
COPY . .

RUN mkdir -p uploads vectorstore \
    && adduser --disabled-password --gecos "" appuser \
    && chown -R appuser:appuser /app /opt/hf
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8000/api/health || exit 1

# ONE worker, on purpose: the answer cache, rate limiter and BM25 cache live in this process,
# and Chroma's local storage is not built for several writers. Do not add --workers.
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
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

# entrypoint.sh: strip Windows line endings (they break a shell script), make it runnable, create the
# local fallback folders, and give appuser the app folder and the model cache.
RUN sed -i 's/\r$//' entrypoint.sh && chmod +x entrypoint.sh \
    && mkdir -p uploads vectorstore avatars \
    && adduser --disabled-password --gecos "" appuser \
    && chown -R appuser:appuser /app /opt/hf
# No "USER appuser" here on purpose: the entrypoint starts as root only to fix the ownership of the
# mounted disk, then drops to appuser before the server starts. The app itself never runs as root.

EXPOSE 8000

# Render tells the app which port to use through $PORT; locally it falls back to 8000.
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/api/health || exit 1

# ONE worker, on purpose: the answer cache, rate limiter and BM25 cache live in this process,
# and Chroma's local storage is not built for several writers. Do not add --workers.
ENTRYPOINT ["./entrypoint.sh"]
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
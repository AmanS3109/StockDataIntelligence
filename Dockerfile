# ──────────────────────────────────────────────────────────────
# Dockerfile — Stock Data Intelligence Dashboard
# ──────────────────────────────────────────────────────────────
# Multi-purpose image: installs Python deps, copies the app,
# and runs the FastAPI server via Uvicorn.
#
# Build:  docker build -t stock-intelligence .
# Run:    docker run -p 8000:8000 stock-intelligence
# ──────────────────────────────────────────────────────────────

FROM python:3.11-slim

# Prevent Python from writing .pyc files and enable unbuffered stdout
# so logs appear instantly in `docker logs`.
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Set working directory inside the container
WORKDIR /app

# Install dependencies first (layer caching — deps change less often
# than application code, so this layer is cached across builds).
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application
COPY . .

# Expose the port Uvicorn will listen on
EXPOSE 8000

# Run the FastAPI server.
# --host 0.0.0.0  → listen on all interfaces (required inside Docker)
# --workers 1     → single worker is fine for SQLite (no write contention)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

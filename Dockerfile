# Image minimal (slim) dan versi spesifik
FROM python:3.12-slim

WORKDIR /app

# Install dependency lebih dulu agar layer ter-cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Buat user non-root, lalu siapkan folder data
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data && chown -R appuser:appuser /app

COPY --chown=appuser:appuser . .

# Jalankan sebagai non-root (least privilege)
USER appuser

EXPOSE 5000

# Secret TIDAK ada di image; disuplai saat docker run (--env-file)
CMD ["gunicorn", "-b", "0.0.0.0:5000", "app:app"]

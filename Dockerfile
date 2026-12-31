FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    EASYOCR_MODULE_PATH=/opt/easyocr VERIFICATION_DB=/data/verification.sqlite \
    OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2

WORKDIR /service
COPY requirements.txt ./
RUN pip install --no-cache-dir torch==2.2.2 torchvision==0.17.2 \
      --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt \
    && python -c "import easyocr; easyocr.Reader(['en'], gpu=False)" \
    && mkdir -p /data && chown 10001:10001 /data
COPY phase_sources ./phase_sources
RUN pip install --no-cache-dir --no-deps \
    ./phase_sources/catalogue_phase ./phase_sources/scanner_phase ./phase_sources/extractor_phase
COPY verification ./verification
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "verification.api:app", "--host", "0.0.0.0", "--port", "8000"]

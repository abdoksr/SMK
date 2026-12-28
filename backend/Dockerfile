# Only the server executable is needed for short-lived, loopback-only restore drills.
FROM mongo:7.0-jammy AS verification
FROM python:3.12-slim-bookworm
COPY --from=verification /usr/bin/mongod /usr/local/bin/mongod
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends libcurl4 libssl3 tesseract-ocr-eng tesseract-ocr-fra tesseract-ocr-ara tesseract-ocr libreoffice-writer fonts-liberation2 fonts-dejavu-core fonts-noto-core \
    && mongod --version && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 10001 smk
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY regulations_ma.json ./
COPY logo-smk.png ./
COPY tests/levels1.txt tests/levels2.txt tests/design29.json tests/bench212.json tests/circulation.json tests/appartement_b.txt tests/appartement_76.txt tests/studio.txt tests/villa_p10.txt tests/verification_a.txt tests/verification_b.txt tests/zoning19.json ./tests/
USER smk
# An explicit, non-secret commit ID enables the preproduction acceptance run.
# No downloaded file, account, token or connection string enters the image.
ARG SMK_P15_BENCH
RUN case "$SMK_P15_BENCH" in \
    studio:*) OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 python -B verify_studio24.py ;; \
    plates:*) OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 python -B verify_sheets23.py ;; \
    sheets:*) OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 python -B verify_sheets22.py ;; \
    building:*) OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 python -B verify_building21.py ;; \
    stairs:*) OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 python -B stair_acceptance.py ;; \
    "") : ;; \
    *) OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 python -B regulation_bench.py ;; \
    esac
CMD ["sh", "-c", "exec uvicorn server:app --no-access-log --host 0.0.0.0 --port ${PORT:-8000}"]

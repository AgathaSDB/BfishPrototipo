# Motor de visión Bfish (Python 3.12). Las ruedas de PyTorch para Linux incluyen
# las librerías CUDA 12; con NVIDIA Container Toolkit el contenedor usa la GPU
# RTX 3070. Sin GPU NVIDIA funciona igualmente en CPU (más lento).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt \
    && pip uninstall -y opencv-python \
    && pip install "opencv-python-headless>=4.10"

COPY . .
RUN useradd --create-home vision && chown -R vision /app
USER vision

EXPOSE 8001
CMD ["python", "-m", "bfish_vision"]

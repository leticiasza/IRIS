FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    IRIS_HOST=0.0.0.0 \
    PORT=8000 \
    IRIS_DATA_DIR=/data \
    IRIS_MODEL_DIR=/app/modelos \
    IRIS_WHISPER_MODELO=base \
    IRIS_AQUECER_MODELOS=true \
    YOLO_AUTOINSTALL=false \
    HF_HUB_DISABLE_TELEMETRY=1 \
    DO_NOT_TRACK=1

ARG IRIS_WHISPER_MODELO=base

RUN apt-get update && apt-get install -y --no-install-recommends \
      libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 iris \
    && useradd --uid 10001 --gid iris --create-home --shell /usr/sbin/nologin iris \
    && mkdir -p /app/modelos/whisper /app/src /app/web /app/scripts /data /home/iris/.cache/huggingface /home/iris/.config \
    && chown -R iris:iris /app/modelos /data /home/iris

WORKDIR /app
COPY requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
      "torch==2.15.0+cpu" "torchvision==0.29.2+cpu" \
    && python -m pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY web/ ./web/
COPY docker/preparar_modelos_container.py ./scripts/preparar_modelos_container.py

RUN mkdir -p /tmp/ultralytics \
    && IRIS_WHISPER_MODELO="${IRIS_WHISPER_MODELO}" YOLO_CONFIG_DIR=/tmp/ultralytics \
       HF_HOME=/tmp/huggingface YOLO_AUTOINSTALL=false \
       python scripts/preparar_modelos_container.py \
    && chown -R iris:iris /app/modelos \
    && rm -rf /tmp/ultralytics /tmp/huggingface

ENV IRIS_WHISPER_MODELO=${IRIS_WHISPER_MODELO} \
    HF_HOME=/home/iris/.cache/huggingface \
    YOLO_CONFIG_DIR=/home/iris/.config

COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 755 /usr/local/bin/docker-entrypoint.sh
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
EXPOSE 8000
CMD ["python", "-m", "iris.api"]

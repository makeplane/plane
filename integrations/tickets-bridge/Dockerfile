FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bridge ./bridge
# /data guarda la memoria del servicio y tiene que ser un volumen para no perderse al actualizar
RUN useradd --create-home bridge && mkdir /data && chown bridge /data
ENV BRIDGE_DB=/data/bridge.db
VOLUME /data
USER bridge
EXPOSE 8090
CMD ["uvicorn", "bridge.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8090"]

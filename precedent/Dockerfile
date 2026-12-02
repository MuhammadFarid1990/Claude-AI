# Precedent app image. Ollama runs on the host, not in this container:
# set OLLAMA_BASE_URL=http://host.docker.internal:11434 (docker-compose.yml does).
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLBACKEND=Agg \
    PRECEDENT_DATA_DIR=/app/data \
    PRECEDENT_CHART_DIR=/app/charts \
    OLLAMA_BASE_URL=http://host.docker.internal:11434

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY config.py app.py ./
COPY .streamlit ./.streamlit
COPY ui ./ui
COPY mcp_server ./mcp_server
COPY knowledge ./knowledge
COPY agent ./agent
COPY passive ./passive
COPY evals ./evals
COPY tests ./tests
RUN mkdir -p /app/data /app/charts && useradd -m precedent && chown -R precedent /app
USER precedent

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]

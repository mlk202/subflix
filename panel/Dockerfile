FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY panel/requirements.txt panel/requirements.txt
RUN pip install -r panel/requirements.txt

COPY panel/ panel/

# Run the panel as an unprivileged user instead of root
RUN useradd --create-home --uid 1000 subflix && mkdir -p /app/data && chown -R subflix:subflix /app
USER subflix

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4)" || exit 1

CMD ["streamlit", "run", "panel/app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", "--browser.gatherUsageStats=false"]

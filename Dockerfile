FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY hydracontext ./hydracontext
RUN pip install --no-cache-dir . && useradd --uid 10001 --create-home context && mkdir /state && chown context /state
USER 10001
ENV STATE_DB=/state/context.db
EXPOSE 8080
CMD ["uvicorn","hydracontext.api:app","--host","0.0.0.0","--port","8080","--workers","1"]

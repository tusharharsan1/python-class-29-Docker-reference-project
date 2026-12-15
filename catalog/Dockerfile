FROM python:3.14 AS build
RUN python -m venv /venv
COPY requirements.txt .
RUN /venv/bin/pip install --no-cache-dir -r requirements.txt

FROM python:3.14-slim
WORKDIR /app
COPY --from=build /venv /venv
COPY app/ ./app/
COPY migrations/ ./migrations/
COPY scripts/ ./scripts/
COPY alembic.ini .
USER 10001:10001
EXPOSE 8000
CMD ["/venv/bin/uvicorn", "app.main:app", "--port", "8000"]

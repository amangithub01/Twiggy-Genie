FROM node:24-slim AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m genie && chown genie /app
COPY --chown=genie *.py ./
COPY --chown=genie data/ ./data/
COPY --from=ui --chown=genie /ui/dist/ ./web/dist/
USER genie
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]

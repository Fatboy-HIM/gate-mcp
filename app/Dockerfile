# Cee Ledger for Railway: builds the web app, then serves it and the API from one Django process.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 CEELEDGER_ENV=production CEELEDGER_BEHIND_PROXY=1
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist ./web_dist
RUN mkdir -p staticfiles && useradd --system --no-create-home --uid 10001 app && chown -R app /app && chmod +x start.sh
# the web process never needs root
USER app
EXPOSE 8000
CMD ["./start.sh"]

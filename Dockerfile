# One image: builds the React UI, then serves it and the API from FastAPI on port 8000.
FROM node:22-alpine AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
# git is used to snapshot branches (git archive); nothing from analyzed repos is ever executed.
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 10001 dependenx
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/samples ./samples
COPY --from=ui /ui/dist /app/frontend/dist
ENV DEPENDENX_DATA_DIR=/data PYTHONUNBUFFERED=1
RUN mkdir -p /data && chown dependenx /data
USER dependenx
EXPOSE 8000
# PORT is set by hosts such as Railway or Render; 8000 locally.
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8000'))"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'"]

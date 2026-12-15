FROM python:3.12-slim
WORKDIR /srv
RUN pip install fastapi uvicorn httpx
COPY app ./app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

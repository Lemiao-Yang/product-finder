FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
WORKDIR /app/backend
EXPOSE 1234
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "1234"]
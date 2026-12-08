FROM python:3.14-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# PyTorch's CPU build, to play against trained models (see
# app/engine/opponents.py; the ml package and its runs are mounted).
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

COPY app ./app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

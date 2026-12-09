FROM python:3.14-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Trained models are played with numpy (app/engine/trained.py), so PyTorch
# is left out. WITH_TORCH=true adds its CPU build, to play a run's model.pt
# checkpoints before they're exported (see app/engine/opponents.py).
ARG WITH_TORCH=false
RUN if [ "$WITH_TORCH" = "true" ]; then \
      pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu; \
    fi

COPY app ./app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

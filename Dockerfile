FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-osd libreoffice-writer libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml /app/
COPY src /app/src
RUN pip install --no-cache-dir torch==2.9.1+cpu torchvision==0.24.1+cpu --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir .
CMD ["pdf-lab","serve","--host","0.0.0.0","--port","8000","--data-dir","/data"]

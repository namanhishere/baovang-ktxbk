FROM python:3.10-slim-bookworm

# Install Tesseract OCR
RUN apt-get update && \
    apt-get install -y tesseract-ocr libtesseract-dev && \
    apt-get clean

WORKDIR /app

COPY server.py .
COPY requirements.txt .
COPY index.html .

RUN pip install --upgrade pip setuptools wheel
RUN pip install --no-cache-dir -r requirements.txt

EXPOSE 8000
CMD ["python", "./server.py"]

# KTXBK Absentee Handling system

Unofficial API service to automate absentee request submission to the KTXBK student portal, with built-in date validation, rate limiting, and a browser-based tester page. Use as backend services with iOS shortcut or MacroDroid in Android device. 

## Features

- Submit absentee requests via `POST /api/baovang`
- CAPTCHA handling using Tesseract OCR
- Daily rate limiting by IP and username
- Business-rule date validation (optional)
- Built-in web UI (`/`) for testing the API

## Tech Stack

- Python 3.10
- `http.server` (no external web framework)
- `requests`, `pytesseract`, `Pillow`, `pytz`, `python-dotenv`
- Docker support

## Project Structure

- `server.py` - API server and automation logic
- `index.html` - Web UI and API documentation page
- `requirements.txt` - Python dependencies
- `Dockerfile` - Container setup

## Requirements

### Local run

- Python 3.10+
- Tesseract OCR installed on your machine

Ubuntu/Debian example:

```bash
sudo apt-get update
sudo apt-get install -y tesseract-ocr libtesseract-dev
```

## Run Locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python server.py
```

Server starts on `http://localhost:8000`.

- API endpoint: `http://localhost:8000/api/baovang`
- Tester/docs UI: `http://localhost:8000/`

## Run with Docker

```bash
docker build -t ktxbk-api .
docker run --rm -p 8000:8000 ktxbk-api
```

## API Reference

### Endpoint

- `POST /api/baovang`

### Request Body (JSON)

```json
{
  "username": "0xxxxx",
  "password": "your_password",
  "fromdate": "25/12/2025",
  "todate": "28/12/2025",
  "reason": "Về  quê thăm gia đình",
  "checkValidate": true
}
```

Required fields:

- `username`
- `password`
- `fromdate` (`DD/MM/YYYY`)
- `todate` (`DD/MM/YYYY`)

Optional fields:

- `reason` (default: empty string)
- `checkValidate` (default: `true`)

## Responses

Success:

```json
{
  "success": true,
  "message": "Absentee request submitted successfully."
}
```

Error:

```json
{
  "success": false,
  "message": "Error details",
  "error": true
}
```

Common status codes:

- `200` - Success
- `400` - Invalid request or validation failure
- `401` - Invalid login credentials
- `409` - Conflict/duplicate-like condition
- `429` - Rate limit exceeded
- `500` - Internal/unexpected error

## Business Rules

- Date format must be `DD/MM/YYYY`
- `todate` cannot be earlier than `fromdate`
- Late declaration is allowed up to 1 day back
- Advance declaration is allowed up to the end of next month

Rate limiting (daily, Asia/Ho_Chi_Minh timezone):

- Max `5` requests per IP
- Max `2` requests per username



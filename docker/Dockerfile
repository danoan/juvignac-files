FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Persistent data lives in /app/data (named volume).
# token.json is referenced by a hardcoded relative path in drive.py,
# so we symlink it into the working directory from the volume mount.
RUN mkdir -p /app/data && ln -s /app/data/token.json /app/token.json

EXPOSE 8000

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

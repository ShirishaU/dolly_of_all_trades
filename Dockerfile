FROM python:3.11-slim

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy project
COPY . .

# Create runtime directories
RUN mkdir -p logs database

COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

# PORT is injected by Railway/Render/App Runner at runtime — default 5050 locally
ENV PORT=5050
EXPOSE $PORT

CMD ["./entrypoint.sh"]

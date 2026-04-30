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

# Expose Flask dashboard
EXPOSE 5050

# Default: dashboard only (live trader opt-in via CMD override)
CMD ["python3", "dashboard/app.py"]

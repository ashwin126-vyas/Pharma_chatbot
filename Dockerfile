# Use official Python 3.10 slim image
FROM python:3.11-slim

# Prevent Python from writing pyc files and enable stdout logging
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Set work directory
WORKDIR /opt/services/pharma-pay-poc

# Install system dependencies (for psycopg2, Pillow, etc.)
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    gcc \
    && apt-get clean

# Install Python dependencies
COPY requirements.txt /opt/services/pharma-pay-poc/
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy project files
COPY . /opt/services/pharma-pay-poc/

# Expose port
EXPOSE 8000

# Run migrations and start server
CMD ["sh", "-c", "python manage.py runserver 0.0.0.0:8000"]
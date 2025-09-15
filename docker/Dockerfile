FROM python:3.10.12

WORKDIR /app

# Install system dependencies including Ollama
RUN apt-get update && \
    apt-get install -y git curl wget && \
    rm -rf /var/lib/apt/lists/*

# Install Ollama
RUN curl -fsSL https://ollama.com/install.sh | sh

# Copy and install requirements
COPY docker/requirements.txt .
RUN pip install -r requirements.txt

# Copy app
COPY .. .

# Pull models during build
RUN ollama serve & \
    sleep 15 && \
    ollama pull kcjby/crowbot:latest && \
    ollama pull nomic-embed-text:latest

# Start script
RUN echo '#!/bin/bash\nollama serve &\nsleep 10\npython main.py' > start.sh && chmod +x start.sh

EXPOSE 11434

CMD ["./start.sh"]
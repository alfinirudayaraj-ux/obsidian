FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PORT=7860 \
    OBSIDIAN_HOST=0.0.0.0

WORKDIR /app
COPY . .
RUN mkdir -p data
EXPOSE 7860

CMD ["sh", "-c", "python -m obsidian serve --host 0.0.0.0 --port ${PORT:-7860}"]

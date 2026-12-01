FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
COPY static ./static
# Chạy bằng người dùng thường, không dùng root
RUN useradd -u 1000 -m app && mkdir -p /app/data && chown app /app/data
USER app
EXPOSE 8080
CMD ["python", "app.py"]

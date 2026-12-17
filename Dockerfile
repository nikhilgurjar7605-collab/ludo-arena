FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# mount a volume on /data so the database survives restarts
ENV DB_PATH=/data/startup_tycoon.db
CMD ["python", "bot.py"]

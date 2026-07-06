FROM python:3.12-slim

WORKDIR /app

# 先裝依賴，善用 build cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 再複製程式碼（.dockerignore 會排除 .env / data 等）
COPY . .

CMD ["python", "bot.py"]

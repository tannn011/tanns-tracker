FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV FLASK_APP=app:create_app
EXPOSE 5001
CMD ["sh", "-c", "flask db upgrade && python run.py"]

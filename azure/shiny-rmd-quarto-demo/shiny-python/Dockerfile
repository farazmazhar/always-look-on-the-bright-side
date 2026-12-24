FROM docker.io/library/python:3.13-slim
RUN pip install --no-cache-dir shiny==1.11.0
WORKDIR /app
COPY app.py .
EXPOSE 8000
USER nobody
CMD ["shiny", "run", "--host", "0.0.0.0", "--port", "8000", "app.py"]

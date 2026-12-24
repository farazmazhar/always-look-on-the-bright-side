FROM docker.io/library/python:3.13-slim
RUN pip install --no-cache-dir azure-storage-blob==12.31.1
COPY publish.py /
CMD ["python", "/publish.py"]

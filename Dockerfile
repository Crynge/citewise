FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[server]"
VOLUME /data
ENV PYTHONUNBUFFERED=1
EXPOSE 8787
CMD ["citewise", "serve", "--db", "/data/citewise.db", "--host", "0.0.0.0"]

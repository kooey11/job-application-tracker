# Python's official slim image is enough: this tool uses only the standard library.
FROM python:3.11-slim

WORKDIR /app
COPY jobs.py .

# The log lives on a mounted volume so it survives the container.
ENV JOBS_FILE=/data/jobs.json
VOLUME /data

ENTRYPOINT ["python3", "jobs.py"]
CMD ["list"]

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY __init__.py ./fault_agent/__init__.py
COPY app ./fault_agent/app
COPY main.py ./fault_agent/main.py
USER 65532:65532
EXPOSE 8080
CMD ["uvicorn", "fault_agent.main:app", "--host", "0.0.0.0", "--port", "8080"]

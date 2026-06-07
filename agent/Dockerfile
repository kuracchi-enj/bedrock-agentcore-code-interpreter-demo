FROM public.ecr.aws/docker/library/python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8080

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY code_interpreter_agent ./code_interpreter_agent

EXPOSE 8080

CMD ["python", "-m", "code_interpreter_agent.runtime_app"]


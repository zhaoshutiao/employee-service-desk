FROM python:3.12-slim
WORKDIR /app
COPY ticket_server.py workbench_server.py ./
COPY web/ web/
COPY knowledge/ knowledge/
RUN mkdir -p /data && useradd --uid 10001 --no-create-home app && chown app:app /data
USER app
EXPOSE 8765
CMD ["python", "ticket_server.py"]

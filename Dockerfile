FROM python:3.12-slim
WORKDIR /app
COPY ticket_server.py workbench_server.py ./
COPY web/ web/
COPY knowledge/ knowledge/
RUN mkdir -p /data
EXPOSE 8765
CMD ["python", "ticket_server.py"]

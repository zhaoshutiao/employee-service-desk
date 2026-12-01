FROM python:3.12-slim
WORKDIR /app
COPY ticket_server.py workbench_server.py knowledge_governance.py evidence_node.py build.py workflow_helpers.py manage.py connect_dify.py ./
COPY evaluation/ evaluation/
COPY scripts/ scripts/
COPY web/ web/
COPY knowledge/ knowledge/
RUN mkdir -p /data
EXPOSE 8765
CMD ["python", "ticket_server.py"]

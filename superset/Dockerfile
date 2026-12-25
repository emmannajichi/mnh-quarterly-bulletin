# This is the dashboard's image. It holds Superset, pinned to the version the dashboard script was
# built and checked on, and the PostgreSQL driver it reads the bulletin's tables with. No data and
# no secrets go into the image.
FROM apache/superset:6.1.0

USER root
RUN uv pip install --no-cache --python /app/.venv/bin/python psycopg2-binary==2.9.13
COPY superset_config.py /app/pythonpath/
COPY build_dashboard.py start.sh /app/mnh/
USER superset

# I run the script through sh, so it needs no execute bit after a git checkout.
CMD ["sh", "/app/mnh/start.sh"]

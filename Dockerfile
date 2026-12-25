# This is the pipeline's image. It holds Python, the locked dependencies and the package, and no
# data. The exports are mounted at run time, so they never end up inside an image.
FROM python:3.14-slim

# I install uv from PyPI, pinned, so the build needs only Docker Hub and PyPI.
RUN pip install --no-cache-dir uv==0.14.0

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app
# I install the dependencies before I copy the code, so editing the code or the README doesn't download them again.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

# A run reads /data and writes /output. It needs no root.
RUN useradd --uid 10001 --no-create-home bulletin && mkdir /output && chown bulletin /output
USER bulletin

ENTRYPOINT ["mnh-bulletin"]
CMD ["run", "--data", "/data", "--out", "/output"]

FROM python:3.12-slim
WORKDIR /opt/datagate
COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
RUN python -m pip install --no-cache-dir ".[standard]" \
    && useradd --create-home --uid 10001 datagate
USER datagate
WORKDIR /home/datagate
ENTRYPOINT ["datagate"]
CMD ["demo"]

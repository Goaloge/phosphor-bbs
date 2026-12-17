FROM python:3.12-slim
WORKDIR /app
# lrzsz liefert Zmodem (sz/rz); Xmodem/Ymodem sind eingebaut
RUN apt-get update && apt-get install -y --no-install-recommends lrzsz && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml ./
COPY phosphor ./phosphor
COPY deploy/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN pip install --no-cache-dir ".[ssh]" && chmod +x /usr/local/bin/docker-entrypoint.sh \
    && useradd -m bbs && mkdir /data && chown bbs /data
USER bbs
VOLUME /data
EXPOSE 2323 2325 2222 8080 24554 1119 2525
# Beim ersten Start: PHOSPHOR_SYSOP_PASSWORD setzen (optional PHOSPHOR_SYSOP, PHOSPHOR_NAME)
ENTRYPOINT ["docker-entrypoint.sh"]

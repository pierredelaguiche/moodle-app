# studyhall in a container: the app, PDF reading, and (optionally) Claude Code for the Chat page.
# Build and run with compose.yaml (README, "Run with Docker"); it mounts your study folder and keeps the data folder outside.
#
#   INSTALL_CLAUDE=0  the default: no Claude Code (it adds about 380 MB). Notes, Model chat and the assistant work with an
#                     API key or a local model. Set 1 to add it with Anthropic's native installer (the claude.ai install script).
#   APP_UID/APP_GID   the user the app runs as. Files it writes into your study folder get this owner on Linux;
#                     Docker Desktop and Colima on macOS map ownership to your user whatever it is.
FROM python:3.12-slim

ARG INSTALL_CLAUDE=0
ARG APP_UID=1000
ARG APP_GID=1000

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd -g "${APP_GID}" app \
 && useradd -m -u "${APP_UID}" -g "${APP_GID}" -s /bin/bash app \
 && mkdir -p /data /study /projects \
 && chown app:app /data /study /projects

WORKDIR /opt/studyhall
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir ".[pdf]"

USER app
ENV HOME=/home/app PATH=/home/app/.local/bin:$PATH
# Claude Code: a headless install. Sign-in comes from CLAUDE_CODE_OAUTH_TOKEN (`claude setup-token` on your computer)
# or ANTHROPIC_API_KEY at run time, never from the image. hasCompletedOnboarding skips the first-run screens that a
# headless `claude -p` cannot answer.
RUN if [ "${INSTALL_CLAUDE}" = "1" ]; then \
      curl -fsSL https://claude.ai/install.sh | bash \
      && claude --version \
      && printf '{"hasCompletedOnboarding": true}\n' > /home/app/.claude.json; \
    fi

# STUDYHALL_BIND: listen on the container's network so Docker can forward the published port (compose.yaml publishes it
# on the host's 127.0.0.1 only). STUDYHALL_CONTAINER: deleted files go to /data/trash. STUDYHALL_STUDY: the mounted folder.
ENV STUDYHALL_HOME=/data STUDYHALL_STUDY=/study STUDYHALL_BIND=0.0.0.0 STUDYHALL_CONTAINER=1 PYTHONUNBUFFERED=1
VOLUME ["/data"]
EXPOSE 8765
ENTRYPOINT ["python", "-m", "studyhall"]
CMD ["serve", "--open", "none"]

FROM node:20-bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY agent-drive/package.json agent-drive/package-lock.json ./agent-drive/
RUN cd agent-drive && npm ci --omit=dev
COPY agent-drive ./agent-drive
COPY agent-insta ./agent-insta
COPY agent-whatsapp ./agent-whatsapp
COPY agent-publisher ./agent-publisher

CMD ["python3", "agent-publisher/approval.py", "serve"]


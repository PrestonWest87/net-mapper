FROM python:3.11-slim

# Install ExaBGP and envsubst
RUN apt-get update && apt-get install -y gettext-base && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir exabgp

WORKDIR /etc/exabgp
RUN mkdir -p /run/exabgp

COPY . .
RUN chmod +x exabgp_webhook.py

# Swap variables in the config and then start ExaBGP
CMD ["/bin/sh", "-c", "envsubst < /etc/exabgp/exabgp.conf > /tmp/exabgp.conf && exabgp /tmp/exabgp.conf"]
# em

A self-hostable self-modifying LLM agent with memory for your discord chats.

## deployment

em assumes a [self-hosted Letta instance](https://docs.letta.com/guides/selfhosting)
is running on the same machine.

Both can be deployed with `docker-compose` as follows:

```yaml
services:
  letta:
    image: letta/letta:latest
    restart: 'unless-stopped'
    volumes:
      - /path/to/data:/var/lib/postgresql/data
    environment:
      - "SECURE=true"
      - "LETTA_SERVER_PASSWORD="
      - "OLLAMA_BASE_URL=" # or your preferred LLM inference provider
    network_mode: 'host'

  bot:
    build:
      context: ./src
    restart: 'unless-stopped'
    environment:
      - "LETTA_API_KEY=" # same as LETTA_SERVER_PASSWORD above
      - "DISCORD_TOKEN="
    network_mode: 'host'
```


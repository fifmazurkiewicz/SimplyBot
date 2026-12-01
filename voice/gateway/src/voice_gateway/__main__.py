"""`python -m voice_gateway` — lokalny serwer (port 8002, ADR 0001 §6)."""

import uvicorn

from voice_gateway.app import create_app

if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=8002)

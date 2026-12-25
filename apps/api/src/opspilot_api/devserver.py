"""Local development server (selector event loop on Windows for psycopg async)."""

import uvicorn

from opspilot_api.core import aio


def main() -> None:
    config = uvicorn.Config("opspilot_api.main:app", host="127.0.0.1", port=8000, log_level="info")
    server = uvicorn.Server(config)
    aio.run(server.serve())


if __name__ == "__main__":
    main()

"""CLI entry point to run the EEWH-BERS FastAPI engine locally."""

from __future__ import annotations

import argparse
import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Run EEWH-BERS Studio local engine")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8788)
    args = parser.parse_args()
    uvicorn.run("eewh_bers.api:app", host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()

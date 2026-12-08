"""CLI entrypoint for launching the FastAPI Backend server via Uvicorn."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
for _path in (str(_PROJECT_ROOT), str(_PROJECT_ROOT / "src")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import uvicorn  # noqa: E402

from fraud_detection.config import load_config  # noqa: E402
from fraud_detection.utils.logger import get_logger  # noqa: E402

logger = get_logger("scripts.run_app")


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for starting the FastAPI server.

    Returns:
        Parsed `argparse.Namespace`.
    """
    parser = argparse.ArgumentParser(
        description="Run the Transaction Fraud Detection FastAPI backend."
    )
    parser.add_argument("--host", type=str, default=None, help="Bind host address.")
    parser.add_argument("--port", type=int, default=None, help="Bind TCP port.")
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Enable Uvicorn auto-reload for local development.",
    )
    return parser.parse_args()


def main() -> None:
    """Launch the FastAPI application with Uvicorn."""
    args = parse_args()
    cfg = load_config()
    host = args.host or cfg.app.api_host
    port = args.port or cfg.app.api_port

    logger.info("Launching FastAPI server on http://%s:%d ...", host, port)
    uvicorn.run(
        "app.api.main:app",
        host=host,
        port=port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()

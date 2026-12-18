"""Start the live service with a Selector event loop on Windows.

psycopg async connections cannot use Windows' default ProactorEventLoop, and
uvicorn 0.54 selects ProactorEventLoop for single-process asyncio runs. This
launcher sets the selector policy and passes ``loop="none"`` so asyncio.run
uses that policy.
"""

import argparse
import asyncio
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--env-file",
        type=Path,
        default=ROOT / ".env" if (ROOT / ".env").exists() else None,
    )
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    uvicorn.run(
        "audit_copilot.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        loop="none",
        env_file=str(args.env_file) if args.env_file else None,
        access_log=False,
    )


if __name__ == "__main__":
    main()

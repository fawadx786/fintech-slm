"""Interactive chat for manual routing tests."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# `python3 router/cli.py` puts this directory first on sys.path, which makes
# `import router` load router.py as a module instead of the package.
sys.path = [str(ROOT)] + [path for path in sys.path if path not in {str(ROOT), str(ROOT / "router")}]

from rich.console import Console
from rich.pretty import pretty_repr

from config import DEFAULT_TENANT_ID, DEFAULT_USER_ID
from router.router import handle_user_message


def main() -> None:
    parser = argparse.ArgumentParser(description="Chat with the SLM router")
    parser.add_argument("--session-id", default=str(uuid.uuid4()))
    parser.add_argument("--tenant-id", default=DEFAULT_TENANT_ID)
    parser.add_argument("--user-id", default=DEFAULT_USER_ID)
    args = parser.parse_args()
    console = Console()
    console.print(f"Session {args.session_id} tenant {args.tenant_id}. Type quit to exit.")
    while True:
        try:
            message = console.input("[bold]you>[/bold] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            break
        if not message:
            continue
        if message.lower() in {"quit", "exit"}:
            break
        result = handle_user_message(
            message,
            session_id=args.session_id,
            tenant_id=args.tenant_id,
            user_id=args.user_id,
        )
        for call in result.get("tool_calls") or []:
            console.print(f"[cyan]tool[/cyan] {call['name']} {json.dumps(call.get('arguments', {}), default=str)}")
            console.print(pretty_repr(call.get("result")))
        console.print(f"[green]router>[/green] {result.get('reply', '')}")


if __name__ == "__main__":
    main()

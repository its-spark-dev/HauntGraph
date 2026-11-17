#!/usr/bin/env python3
"""Run a Python module as ``__main__`` with every network entry point blocked.

    python scripts/ci/offline_run.py --log LOG.jsonl -m MODULE [args...]
    python scripts/ci/offline_run.py --log LOG.jsonl -c CODE

Patches ``socket.socket.connect/connect_ex/sendto``, ``socket.create_connection``,
``socket.getaddrinfo``, ``socket.gethostbyname[_ex]``. Each attempt raises
``OSError`` and is appended to LOG as one JSON line. Exits with the module's exit
status. Stdlib only.
"""

from __future__ import annotations

import json
import runpy
import socket
import sys

_log_path: str | None = None


def _record(api: str, detail: object) -> None:
    entry = json.dumps({"api": api, "detail": repr(detail)})
    if _log_path:
        with open(_log_path, "a", encoding="utf-8") as fh:
            fh.write(entry + "\n")


def _blocked(api: str, method: bool = False):
    def _raise(*args, **kwargs):
        _record(api, args[1:] if method else args)
        raise OSError(f"network access blocked by HauntGraph offline gate: {api}")

    return _raise


def install_blocks() -> None:
    for name in ("connect", "connect_ex", "sendto"):
        setattr(socket.socket, name, _blocked(f"socket.socket.{name}", method=True))
    for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
        setattr(socket, name, _blocked(f"socket.{name}"))


def main(argv: list[str]) -> int:
    global _log_path
    if len(argv) < 4 or argv[0] != "--log" or argv[2] not in ("-m", "-c"):
        print(__doc__, file=sys.stderr)
        return 2
    _log_path = argv[1]
    open(_log_path, "a", encoding="utf-8").close()  # always create the log
    mode, target, rest = argv[2], argv[3], argv[4:]
    install_blocks()
    try:
        if mode == "-m":
            sys.argv = [target, *rest]
            runpy.run_module(target, run_name="__main__", alter_sys=True)
        else:
            sys.argv = ["-c", *rest]
            exec(compile(target, "<offline_run -c>", "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        print(code, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

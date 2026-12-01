"""Start and stop the web dashboard in the background.

    python3 dashboard/ctl.py on       start the server if needed, then open the browser
    python3 dashboard/ctl.py off      stop the server
    python3 dashboard/ctl.py status   say whether it is running

The running server is found by its listening port, so nothing is written to disk.
A process on the port that is not this dashboard is reported and left alone.
"""

import argparse
import os
import signal
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from typing import Optional

SERVER = Path(__file__).resolve().parent / "server.py"
DEFAULT_PORT = 8787
START_TIMEOUT_SECONDS = 10
STOP_TIMEOUT_SECONDS = 5


def listening_pid(port: int) -> Optional[int]:
    result = subprocess.run(
        ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], capture_output=True, text=True
    )
    pids = result.stdout.split()
    return int(pids[0]) if pids else None


def command_of(pid: int) -> str:
    result = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True)
    return result.stdout.strip()


def is_dashboard(pid: int) -> bool:
    return "dashboard/server.py" in command_of(pid)


def wait_until(condition, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.1)
    return condition()


def turn_on(port: int, open_browser: bool) -> int:
    url = f"http://127.0.0.1:{port}/"
    pid = listening_pid(port)
    if pid is not None and not is_dashboard(pid):
        print(f"Port {port} is used by another program (pid {pid}: {command_of(pid)}). Nothing started.")
        return 1
    if pid is None:
        process = subprocess.Popen(
            [sys.executable, str(SERVER), "--port", str(port), "--no-browser"],
            cwd=SERVER.parent.parent,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        started = wait_until(
            lambda: listening_pid(port) is not None or process.poll() is not None, START_TIMEOUT_SECONDS
        )
        pid = listening_pid(port)
        if not started or pid is None:
            print(f"The dashboard did not start. Run `python3 {SERVER} --port {port}` to see the error.")
            return 1
        print(f"Dashboard started (pid {pid}): {url}")
    else:
        print(f"Dashboard already running (pid {pid}): {url}")
    print(f"Reading {SERVER.parent.parent / 'PNLRebalance'}")
    if open_browser:
        webbrowser.open(url)
    return 0


def turn_off(port: int) -> int:
    pid = listening_pid(port)
    if pid is None:
        print(f"Dashboard is not running on port {port}.")
        return 0
    if not is_dashboard(pid):
        print(f"Port {port} is used by another program (pid {pid}: {command_of(pid)}). Left alone.")
        return 1
    os.kill(pid, signal.SIGTERM)
    if not wait_until(lambda: listening_pid(port) is None, STOP_TIMEOUT_SECONDS):
        print(f"Dashboard (pid {pid}) did not stop within {STOP_TIMEOUT_SECONDS} seconds.")
        return 1
    print(f"Dashboard stopped (pid {pid}).")
    return 0


def status(port: int) -> int:
    pid = listening_pid(port)
    if pid is None:
        print(f"Dashboard is not running on port {port}.")
    elif is_dashboard(pid):
        print(f"Dashboard is running (pid {pid}): http://127.0.0.1:{port}/")
    else:
        print(f"Port {port} is used by another program (pid {pid}: {command_of(pid)}).")
    return 0


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Start or stop the web dashboard.")
    parser.add_argument("action", choices=["on", "off", "status"])
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true", help="with `on`, do not open a browser window")
    args = parser.parse_args(argv)
    if args.action == "on":
        return turn_on(args.port, not args.no_browser)
    if args.action == "off":
        return turn_off(args.port)
    return status(args.port)


if __name__ == "__main__":
    sys.exit(main())

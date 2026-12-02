"""Start and stop the web dashboard in the background.

    python3 dashboard/ctl.py on       start the server if needed, then open the browser
    python3 dashboard/ctl.py off      stop the server
    python3 dashboard/ctl.py status   say whether it is running, and whether it starts at login

    python3 dashboard/ctl.py autostart on    start the server at every login (macOS), and now
    python3 dashboard/ctl.py autostart off   stop doing that; a running server keeps running

The running server is found by its listening port, so starting and stopping write nothing to disk.
A process on the port that is not this dashboard is reported and left alone.

Autostart is one launchd agent file in ~/Library/LaunchAgents. At login it runs this script's
`on --no-browser`, so there is still one way the server gets started. The agent names this clone;
after moving or deleting the clone, turn autostart on again from the new place.
"""

import argparse
import os
import plistlib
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

AGENT_LABEL = "local.tradingviewscript.dashboard"
AGENT_FILE = Path.home() / "Library" / "LaunchAgents" / f"{AGENT_LABEL}.plist"
AGENT_LOG = Path.home() / "Library" / "Logs" / "tradingview-dashboard.log"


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
        wait_until(lambda: listening_pid(port) is not None or process.poll() is not None, START_TIMEOUT_SECONDS)
        pid = listening_pid(port)
        if pid is None:
            why = f"it exited with code {process.returncode}" if process.poll() is not None else f"it was not listening after {START_TIMEOUT_SECONDS} seconds"
            print(f"The dashboard did not start: {why}. Run `python3 {SERVER} --port {port}` to see the error.")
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


def launch_agent(port: int) -> dict:
    """The launchd agent that runs `on --no-browser` at login. The server it starts outlives the agent's run."""
    return {
        "Label": AGENT_LABEL,
        "ProgramArguments": [sys.executable, str(Path(__file__).resolve()), "on", "--no-browser", "--port", str(port)],
        "RunAtLoad": True,
        "AbandonProcessGroup": True,
        "StandardOutPath": str(AGENT_LOG),
        "StandardErrorPath": str(AGENT_LOG),
    }


def launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def agent_target() -> str:
    return f"gui/{os.getuid()}/{AGENT_LABEL}"


def autostart_on(port: int) -> int:
    AGENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    launchctl("bootout", agent_target())
    AGENT_FILE.write_bytes(plistlib.dumps(launch_agent(port)))
    loaded = launchctl("bootstrap", f"gui/{os.getuid()}", str(AGENT_FILE))
    if loaded.returncode != 0:
        print(f"launchd did not accept {AGENT_FILE}: {loaded.stderr.strip() or loaded.stdout.strip()}")
        return 1
    # Loading the agent runs it once, so the server is also started now.
    running = wait_until(lambda: listening_pid(port) is not None, START_TIMEOUT_SECONDS)
    print(f"Autostart is on: the dashboard starts at every login, from {Path(__file__).resolve().parent.parent}")
    print(f"Agent file: {AGENT_FILE}")
    if not running:
        print(f"The dashboard did not start just now. See {AGENT_LOG}")
        return 1
    return status(port)


def autostart_off() -> int:
    launchctl("bootout", agent_target())
    if AGENT_FILE.exists():
        AGENT_FILE.unlink()
        print(f"Autostart is off. Removed {AGENT_FILE}")
    else:
        print("Autostart was not on.")
    return 0


def autostart_status() -> int:
    if not AGENT_FILE.exists():
        print("Autostart is off.")
        return 0
    script = Path(plistlib.loads(AGENT_FILE.read_bytes())["ProgramArguments"][1])
    loaded = launchctl("print", agent_target()).returncode == 0
    if not script.exists():
        print(f"Autostart is broken: it points at {script}, which no longer exists. Run `autostart on` again here.")
    elif not loaded:
        print(f"Autostart is installed but launchd has not loaded it. Run `autostart on` again. ({AGENT_FILE})")
    else:
        print(f"Autostart is on: the dashboard starts at every login, from {script.parent.parent}")
    return 0


def autostart(state: str, port: int) -> int:
    if sys.platform != "darwin":
        print("Autostart uses launchd and is available on macOS only.")
        return 1
    if state == "on":
        return autostart_on(port)
    if state == "off":
        return autostart_off()
    return autostart_status()


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Start or stop the web dashboard.")
    parser.add_argument("action", choices=["on", "off", "status", "autostart"])
    parser.add_argument("state", nargs="?", choices=["on", "off", "status"], default="status", help="with `autostart`")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true", help="with `on`, do not open a browser window")
    args = parser.parse_args(argv)
    if args.action == "on":
        return turn_on(args.port, not args.no_browser)
    if args.action == "off":
        return turn_off(args.port)
    if args.action == "autostart":
        return autostart(args.state, args.port)
    status(args.port)
    return autostart_status() if sys.platform == "darwin" else 0


if __name__ == "__main__":
    sys.exit(main())

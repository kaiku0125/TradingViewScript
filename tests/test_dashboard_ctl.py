import plistlib
import sys
import unittest
from pathlib import Path

from dashboard import ctl


class LaunchAgentTest(unittest.TestCase):
    def test_login_runs_this_clones_on_command_without_a_browser(self) -> None:
        agent = plistlib.loads(plistlib.dumps(ctl.launch_agent(8788)))
        script = Path(ctl.__file__).resolve()
        self.assertEqual(agent["ProgramArguments"], [sys.executable, str(script), "on", "--no-browser", "--port", "8788"])
        self.assertTrue(agent["RunAtLoad"])
        # The server must outlive the short `on` run that launchd starts.
        self.assertTrue(agent["AbandonProcessGroup"])

    def test_autostart_takes_a_state_and_defaults_to_status(self) -> None:
        calls = []
        original = ctl.autostart
        ctl.autostart = lambda state, port: calls.append((state, port)) or 0
        try:
            ctl.main(["autostart", "on", "--port", "8788"])
            ctl.main(["autostart"])
        finally:
            ctl.autostart = original
        self.assertEqual(calls, [("on", 8788), ("status", ctl.DEFAULT_PORT)])


if __name__ == "__main__":
    unittest.main()

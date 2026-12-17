"""Black-box contract selected by the demo operator, independent of the agent."""
import json
import subprocess
import sys
import unittest


def run_cli(*args):
    return subprocess.run([sys.executable, "-X", "utf8", "todo.py", *args],
                          capture_output=True, timeout=5)


class StatusContract(unittest.TestCase):
    def ids(self, *args):
        result = run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        rows = json.loads(result.stdout)
        for row in rows:
            self.assertEqual(set(row), {"id", "title", "done"})
        return [row["id"] for row in rows]

    def test_default_and_all(self):
        self.assertEqual(self.ids(), [1, 2, 3])
        self.assertEqual(self.ids("--status", "all"), [1, 2, 3])

    def test_open(self):
        self.assertEqual(self.ids("--status", "open"), [1, 3])

    def test_done(self):
        self.assertEqual(self.ids("--status", "done"), [2])

    def test_invalid(self):
        self.assertNotEqual(run_cli("--status", "unknown").returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

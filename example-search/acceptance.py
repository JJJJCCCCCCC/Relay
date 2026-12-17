"""Check the public CLI. Deliberately independent of the implementation."""
import json
import subprocess
import sys
import unittest


class Search(unittest.TestCase):
    def ids(self, query):
        p = subprocess.run([sys.executable, "-X", "utf8", "todo.py", "--query", query],
                           capture_output=True, timeout=5)
        self.assertEqual(p.returncode, 0, p.stderr.decode())
        return [item["id"] for item in json.loads(p.stdout)]

    def test_chinese(self):
        self.assertEqual(self.ids("整理"), [1, 4])

    def test_english(self):
        self.assertEqual(self.ids(" GiT "), [1, 3])

    def test_empty(self):
        self.assertEqual(self.ids("  "), [1, 2, 3, 4])
        self.assertEqual(self.ids(""), [1, 2, 3, 4])

    def test_missing(self):
        self.assertEqual(self.ids("火星"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)

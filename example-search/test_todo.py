import unittest
from todo import list_items, ITEMS


class Original(unittest.TestCase):
    def test_original(self):
        self.assertEqual(list_items(), ITEMS)
        self.assertIsNot(list_items(), ITEMS)

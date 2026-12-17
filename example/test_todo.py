import unittest
from todo import ITEMS, list_items


class ListTests(unittest.TestCase):
    def test_order(self):
        self.assertEqual([item["id"] for item in list_items()], [1, 2, 3])

    def test_copy(self):
        self.assertIsNot(list_items(), ITEMS)

"""Tiny read-only list. Run with python todo.py."""
import json

ITEMS = [
    {"id": 1, "title": "整理书架", "done": False},
    {"id": 2, "title": "买咖啡豆", "done": True},
    {"id": 3, "title": "预约球场", "done": False},
]


def list_items():
    return list(ITEMS)


if __name__ == "__main__":
    print(json.dumps(list_items(), ensure_ascii=False))

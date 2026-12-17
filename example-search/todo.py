"""Pocket List • personal reading list."""
import json

ITEMS = [
    {"id": 1, "title": "整理 Git 笔记"},
    {"id": 2, "title": "预约球场"},
    {"id": 3, "title": "复习 git 命令"},
    {"id": 4, "title": "整理书架"},
]


def list_items():
    return list(ITEMS)


if __name__ == "__main__":
    print(json.dumps(list_items(), ensure_ascii=False))

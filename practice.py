"""Launch a fresh, repeatable online practice repository from the packaged Git baseline."""
from pathlib import Path
import subprocess
import sys

from relay.workspace import git

ROOT = Path(__file__).resolve().parent


def prepare():
    repo = ROOT / ".sandbox" / "stock-practice"
    bundle = ROOT / "evidence" / "stock-strict.bundle"
    if not repo.exists():
        repo.parent.mkdir(exist_ok=True)
        git(ROOT, "clone", "-q", "-b", "main", str(bundle), str(repo))
    if repo.resolve() != repo or not (repo/".git").is_dir():
        raise ValueError("练习目录无效，请检查 .sandbox/stock-practice")
    base = git(ROOT,"bundle","list-heads",str(bundle),"refs/heads/main").decode().split()[0]
    git(repo,"cat-file","-e",base+"^{commit}")
    return [sys.executable, "-B", "-X","utf8","-m","relay.web","--port","0","--open",
            "--repo",str(repo),"--check","python -m unittest -v test_base",
            "--practice-base",str(repo),base,"--out",str(ROOT/".runs"/"stock")]


if __name__ == "__main__":
    print("在线库存练习 · 请连接模型，输入“帮我找到快没货的商品”。使用初始副本可重复演示。")
    sys.exit(subprocess.call(prepare(),cwd=ROOT))

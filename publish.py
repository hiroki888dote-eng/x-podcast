# -*- coding: utf-8 -*-
"""
publish.py
===========
site フォルダの中身を GitHub Pages に公開するプログラムです。

ふつうに git に積み上げていくと、毎日の MP3 が履歴にたまり続けて
リポジトリがどんどん重くなります。
そこで「公開用の枝（gh-pages）」は、毎回まっさらな1回分だけで上書きします。
（プログラム本体は main の枝に、ふつうに保存されます）

使い方:
  python publish.py
"""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE / "site"
CONFIG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))

# この PC では git にログイン情報が保存されていないので、
# gh（GitHub のコマンド）のログインを借りて push する
GIT_AUTH = ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]


def run(args: list[str], cwd: Path) -> None:
    subprocess.run(args, cwd=cwd, check=True)


def main() -> None:
    repo_url = f"https://github.com/{CONFIG['github_repo']}.git"
    # ignore_cleanup_errors: Windows で .git の後片付けに失敗しても止まらないように
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        # site の中身を一時フォルダにコピー
        shutil.copytree(SITE, tmp, dirs_exist_ok=True)
        (tmp / ".nojekyll").touch()  # GitHub に「そのまま公開して」と伝える目印

        run(["git", "init", "-q", "-b", "gh-pages"], tmp)
        run(["git", "add", "-A"], tmp)
        run(["git", "-c", "user.name=x-podcast", "-c", "user.email=x-podcast@users.noreply.github.com",
             "commit", "-q", "-m", "公開を更新"], tmp)
        # --force で「前の公開分」をまるごと置きかえる
        run(["git", *GIT_AUTH, "push", "-q", "--force", repo_url, "gh-pages"], tmp)
    print(f"公開しました: {CONFIG['site_url']}")


if __name__ == "__main__":
    main()

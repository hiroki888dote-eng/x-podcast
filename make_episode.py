# -*- coding: utf-8 -*-
"""
make_episode.py
================
「読み上げ原稿（JSONファイル）」から、ポッドキャストの1回分を作るプログラムです。

やること:
  1. 原稿の段落を1つずつ、無料の音声（Microsoft Edge の読み上げ）で MP3 にする
  2. それらをつなげて 1本の MP3 ファイルにする  → site/episodes/日付.mp3
  3. 回の一覧（site/episodes.json）に追加する
  4. ポッドキャストアプリ用の配信ファイル（site/feed.xml）と
     ブラウザ用のページ（site/index.html）を作り直す

使い方:
  python make_episode.py work/2026-12-13.json
"""

import asyncio
import html
import json
import sys
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from pathlib import Path

import edge_tts  # 無料の読み上げライブラリ（pip install edge-tts）

# ---- 場所の設定 ---------------------------------------------------------
HERE = Path(__file__).resolve().parent      # このファイルがあるフォルダ
SITE = HERE / "site"                         # スマホに公開するファイルの置き場
EPISODES_DIR = SITE / "episodes"             # MP3 の置き場
EPISODES_JSON = SITE / "episodes.json"       # これまでの回の一覧
CONFIG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))

JST = timezone(timedelta(hours=9))           # 日本時間

# edge-tts が出す MP3 は「1秒 = 6000バイト」(48kbps)。長さの計算に使う
BYTES_PER_SEC = 6000


async def speak(text: str, voice: str) -> bytes:
    """文章を音声にして、MP3 のデータ（バイト列）を返す"""
    data = b""
    communicate = edge_tts.Communicate(text, voice, rate=CONFIG.get("rate", "+0%"))
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            data += chunk["data"]
    return data


async def build_audio(paragraphs: list[dict | str]) -> bytes:
    """段落を順番に読み上げて、1本の MP3 につなげる"""
    audio = b""
    for i, p in enumerate(paragraphs, 1):
        # 段落は「文字列」か {"text": ..., "voice": "sub"} の形で書ける
        if isinstance(p, str):
            text, voice_key = p, "main"
        else:
            text, voice_key = p["text"], p.get("voice", "main")
        voice = CONFIG["voices"][voice_key]
        print(f"  読み上げ中 {i}/{len(paragraphs)} ({voice})")
        audio += await speak(text, voice)
    return audio


def load_episodes() -> list[dict]:
    if EPISODES_JSON.exists():
        return json.loads(EPISODES_JSON.read_text(encoding="utf-8"))
    return []


def show_notes_html(ep: dict) -> str:
    """ポッドキャストアプリに表示する「説明文」を作る（訳文と元の投稿へのリンク）"""
    parts = [f"<p>{html.escape(ep.get('summary', ''))}</p>"]
    for post in ep.get("posts", []):
        parts.append(
            f"<p><b>@{html.escape(post['account'])}</b>: {html.escape(post['ja'])}"
            f"<br><a href=\"{html.escape(post['url'])}\">元の投稿</a></p>"
        )
    return "".join(parts)


def write_feed(episodes: list[dict]) -> None:
    """ポッドキャストアプリが読む feed.xml を作る"""
    base = CONFIG["site_url"].rstrip("/")
    items = []
    for ep in episodes:
        mp3_url = f"{base}/episodes/{ep['file']}"
        items.append(f"""
    <item>
      <title>{html.escape(ep['title'])}</title>
      <description><![CDATA[{show_notes_html(ep)}]]></description>
      <enclosure url="{mp3_url}" length="{ep['bytes']}" type="audio/mpeg"/>
      <guid isPermaLink="false">{html.escape(ep['file'])}</guid>
      <pubDate>{ep['pubDate']}</pubDate>
      <itunes:duration>{ep['seconds']}</itunes:duration>
    </item>""")

    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>{html.escape(CONFIG['title'])}</title>
    <link>{base}/</link>
    <language>ja</language>
    <description>{html.escape(CONFIG['description'])}</description>
    <itunes:author>{html.escape(CONFIG['title'])}</itunes:author>
    <itunes:image href="{base}/cover.png"/>
    <itunes:explicit>false</itunes:explicit>
    <itunes:block>Yes</itunes:block>{''.join(items)}
  </channel>
</rss>
"""
    # itunes:block = Apple の検索に載せない（自分だけで聞くため）
    (SITE / "feed.xml").write_text(feed, encoding="utf-8")


def write_index(episodes: list[dict]) -> None:
    """ブラウザで開くと、回の一覧と再生ボタンが出るページを作る"""
    base = CONFIG["site_url"].rstrip("/")
    rows = []
    for ep in episodes:
        posts = "".join(
            f"<li><b>@{html.escape(p['account'])}</b> {html.escape(p['ja'])} "
            f"<a href=\"{html.escape(p['url'])}\">元の投稿</a></li>"
            for p in ep.get("posts", [])
        )
        rows.append(f"""
  <section>
    <h2>{html.escape(ep['title'])}</h2>
    <audio controls preload="none" src="episodes/{ep['file']}"></audio>
    <details><summary>内容を読む（{len(ep.get('posts', []))}件）</summary><ul>{posts}</ul></details>
  </section>""")

    page = f"""<!DOCTYPE html>
<html lang="ja"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{html.escape(CONFIG['title'])}</title>
<link rel="apple-touch-icon" href="cover.png">
<style>
  body {{ font-family: -apple-system, "Hiragino Sans", sans-serif; max-width: 640px; margin: 0 auto; padding: 16px; line-height: 1.6; color: #222; }}
  h1 {{ font-size: 1.4em; }}
  section {{ border-top: 1px solid #ddd; padding: 12px 0; }}
  h2 {{ font-size: 1.05em; margin: 0 0 8px; }}
  audio {{ width: 100%; }}
  .feed {{ background: #f3f0ff; padding: 12px; border-radius: 10px; font-size: .9em; word-break: break-all; }}
  button {{ font-size: 1em; padding: 6px 12px; margin-top: 6px; }}
  li {{ margin-bottom: 8px; }}
</style>
</head><body>
<h1>🎧 {html.escape(CONFIG['title'])}</h1>
<div class="feed">
  ポッドキャストアプリで聞くときは、このURLを登録してください：<br>
  <code id="u">{base}/feed.xml</code><br>
  <button onclick="navigator.clipboard.writeText(document.getElementById('u').textContent);this.textContent='コピーしました'">URLをコピー</button>
</div>
{''.join(rows) if rows else '<p>まだ回がありません。</p>'}
</body></html>
"""
    (SITE / "index.html").write_text(page, encoding="utf-8")


def main() -> None:
    if len(sys.argv) < 2:
        print("使い方: python make_episode.py work/日付.json")
        sys.exit(1)

    script = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    EPISODES_DIR.mkdir(parents=True, exist_ok=True)

    # 1〜2. 音声を作って保存
    print(f"「{script['title']}」の音声を作ります…")
    audio = asyncio.run(build_audio(script["script"]))
    file_name = f"{script['date']}.mp3"
    (EPISODES_DIR / file_name).write_bytes(audio)
    seconds = len(audio) // BYTES_PER_SEC
    print(f"  できました: {file_name}（約{seconds // 60}分{seconds % 60}秒）")

    # 3. 一覧に追加（同じ日付があれば置きかえ）。新しい回が上に来るように並べる
    episodes = [e for e in load_episodes() if e["file"] != file_name]
    episodes.append({
        "file": file_name,
        "title": script["title"],
        "summary": script.get("summary", ""),
        "posts": script.get("posts", []),
        "bytes": len(audio),
        "seconds": seconds,
        "pubDate": format_datetime(datetime.now(JST)),
    })
    episodes.sort(key=lambda e: e["file"], reverse=True)

    # 古い回は消す（スマホとサーバーの容量のため）
    keep = CONFIG.get("keep_episodes", 30)
    for old in episodes[keep:]:
        (EPISODES_DIR / old["file"]).unlink(missing_ok=True)
    episodes = episodes[:keep]

    EPISODES_JSON.write_text(json.dumps(episodes, ensure_ascii=False, indent=2), encoding="utf-8")

    # 4. 配信ファイルとページを作り直す
    write_feed(episodes)
    write_index(episodes)
    print("feed.xml と index.html を更新しました。")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""GitHub Trending (日間・週間・月間) の説明文を MyMemory で日本語訳し、
DAILY.md / WEEKLY.md / README.md と GitHub Pages 用 daily.html / weekly.html / index.html を生成する。

- Trending には公式 API がないため公開ページの HTML を解析する (1日1回)。
- MyMemory Get API: q は最大 500 bytes。匿名は 5,000 chars/day、
  有効なメールアドレスを de パラメータで渡すと 50,000 chars/day。
  メールアドレスは環境変数 MYMEMORY_EMAIL (GitHub Secrets) から読む。
- 翻訳結果は data/translation-cache.json にキャッシュし、
  同じ説明文は再翻訳しない (月間リストは日々の重なりが大きいため)。
- 翻訳に失敗した説明文は原文のまま出し、キャッシュしないので翌日再試行する。
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_FILE = ROOT / "data" / "translation-cache.json"
# GitHub Pages は main ブランチ直下を公開する。月間がトップ (index.html)、週間は weekly.html。
PERIODS = [
    {"key": "daily", "label": "日間", "since_label": "今日",
     "url": "https://github.com/trending?since=daily",
     "md": ROOT / "DAILY.md", "html": ROOT / "daily.html"},
    {"key": "weekly", "label": "週間", "since_label": "今週",
     "url": "https://github.com/trending?since=weekly",
     "md": ROOT / "WEEKLY.md", "html": ROOT / "weekly.html"},
    {"key": "monthly", "label": "月間", "since_label": "今月",
     "url": "https://github.com/trending?since=monthly",
     "md": ROOT / "README.md", "html": ROOT / "index.html"},
]
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
JST = timezone(timedelta(hours=9))
MAX_Q_BYTES = 450  # 仕様上限 500 bytes に対する余裕


def fetch(url: str) -> str:
    req = urllib.request.Request(
        url, headers={"User-Agent": "githubtrending/1.0 (+https://github.com/moriok0918/githubtrending)"}
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read().decode("utf-8", "ignore")


def clean(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_trending(page: str) -> list[dict]:
    repos = []
    for article in re.findall(r'<article class="Box-row".*?</article>', page, re.S):
        m = re.search(r'<h2[^>]*>.*?<a[^>]+href="/([^"/]+/[^"/]+)"', article, re.S)
        if not m:
            continue
        full_name = m.group(1)
        p = re.search(r'<p class="col-9[^"]*"[^>]*>(.*?)</p>', article, re.S)
        lang = re.search(r'itemprop="programmingLanguage">([^<]+)<', article)
        stars = re.search(r'href="/' + re.escape(full_name) + r'/stargazers"[^>]*>(.*?)</a>', article, re.S)
        forks = re.search(r'href="/' + re.escape(full_name) + r'/forks"[^>]*>(.*?)</a>', article, re.S)
        period_stars = re.search(r"([\d,]+)\s+stars (?:today|this week|this month)", article)
        repos.append(
            {
                "full_name": full_name,
                "url": f"https://github.com/{full_name}",
                "description": clean(p.group(1)) if p else "",
                "language": lang.group(1).strip() if lang else "",
                "stars": clean(stars.group(1)) if stars else "",
                "forks": clean(forks.group(1)) if forks else "",
                "stars_this_period": period_stars.group(1) if period_stars else "",
            }
        )
    return repos


def detect_source_lang(text: str) -> str | None:
    """None は翻訳不要 (日本語)。漢字中心で仮名がなければ中国語とみなす。"""
    if re.search(r"[ぁ-んァ-ヶ]", text):
        return None
    han = len(re.findall(r"[一-鿿]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if han > 0 and han * 2 >= latin:
        return "zh-CN"
    return "en"


def chunk_text(text: str) -> list[str]:
    """500 bytes 上限に収まるよう文単位で分割する。"""
    if len(text.encode()) <= MAX_Q_BYTES:
        return [text]
    chunks, current = [], ""
    for part in re.split(r"(?<=[.!?。！？])\s+", text):
        candidate = f"{current} {part}".strip() if current else part
        if len(candidate.encode()) <= MAX_Q_BYTES:
            current = candidate
            continue
        if current:
            chunks.append(current)
        while len(part.encode()) > MAX_Q_BYTES:  # 1文が長すぎる場合は強制分割
            cut = part.encode()[:MAX_Q_BYTES].decode("utf-8", "ignore")
            cut = cut.rsplit(" ", 1)[0] or cut
            chunks.append(cut)
            part = part[len(cut):].strip()
        current = part
    if current:
        chunks.append(current)
    return chunks


class QuotaExhausted(Exception):
    pass


def translate_chunk(text: str, source_lang: str, email: str) -> str:
    params = {"q": text, "langpair": f"{source_lang}|ja"}
    if email:
        params["de"] = email
    url = MYMEMORY_URL + "?" + urllib.parse.urlencode(params)
    try:
        data = json.loads(fetch(url))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise QuotaExhausted("MyMemory HTTP 429") from e
        raise
    if data.get("quotaFinished"):
        raise QuotaExhausted("MyMemory quotaFinished")
    translated = (data.get("responseData") or {}).get("translatedText", "").strip()
    if str(data.get("responseStatus")) != "200" or not translated:
        raise RuntimeError(f"MyMemory error: {data.get('responseStatus')} {data.get('responseDetails')}")
    if "MYMEMORY WARNING" in translated or "QUERY LENGTH LIMIT" in translated:
        raise QuotaExhausted(translated[:120])
    return translated


def translate(text: str, email: str, cache: dict) -> tuple[str, bool]:
    """(日本語訳, 成功したか) を返す。失敗時は原文を返す。"""
    if not text:
        return "（説明なし）", True
    source_lang = detect_source_lang(text)
    if source_lang is None:
        return text, True
    key = hashlib.sha256(f"{source_lang}|{text}".encode()).hexdigest()
    if key in cache:
        return cache[key], True
    parts = []
    for chunk in chunk_text(text):
        parts.append(translate_chunk(chunk, source_lang, email))
        time.sleep(0.5)
    translated = "".join(parts) if source_lang == "zh-CN" else " ".join(parts)
    cache[key] = translated
    return translated, True


def meta_parts(repo: dict, period: dict, escape: bool = False) -> list[str]:
    def e(text: str) -> str:
        return html.escape(text) if escape else text

    meta = []
    if repo["language"]:
        meta.append(e(repo["language"]) if escape else f"言語: {repo['language']}")
    if repo["stars"]:
        meta.append(f"★ {e(repo['stars'])}")
    if repo["stars_this_period"]:
        meta.append(f"{period['since_label']} +{e(repo['stars_this_period'])} ★")
    if repo["forks"]:
        meta.append(f"Fork {e(repo['forks'])}")
    return meta


def render(repos: list[dict], now: datetime, period: dict) -> str:
    lines = [
        f"# GitHub Trending（{period['label']}）日本語訳",
        "",
        " / ".join(f"[{p['label']}]({p['md'].name})" for p in PERIODS) + " / "
        "[GitHub Pages](https://moriok0918.github.io/githubtrending/)",
        "",
        f"更新: {now:%Y-%m-%d %H:%M} JST / 出典: [GitHub Trending（{period['label']}）]({period['url']}) / "
        "翻訳: [MyMemory](https://mymemory.translated.net/doc/spec.php)",
        "",
        "説明文の日本語訳は機械翻訳です。原文も併記しています。",
        "",
    ]
    for i, repo in enumerate(repos, 1):
        lines += [
            f"## {i}. [{repo['full_name']}]({repo['url']})",
            "",
            f"- 日本語訳: {repo['description_ja']}",
            f"- 原文: {repo['description'] or '（説明なし）'}",
        ]
        meta = meta_parts(repo, period)
        if meta:
            lines.append("- " + " / ".join(meta))
        lines.append("")
    return "\n".join(lines)


def render_html(repos: list[dict], now: datetime, period: dict) -> str:
    """GitHub Pages 用の静的ページ。Markdown と同じ内容をカード形式で出す。"""
    cards = []
    for i, repo in enumerate(repos, 1):
        cards.append(
            f"""    <article>
      <h2><span class="rank">{i}.</span> <a href="{html.escape(repo['url'], quote=True)}">{html.escape(repo['full_name'])}</a></h2>
      <p class="ja">{html.escape(repo['description_ja'])}</p>
      <p class="orig">{html.escape(repo['description'] or '（説明なし）')}</p>
      <p class="meta">{' / '.join(meta_parts(repo, period, escape=True))}</p>
    </article>"""
        )
    nav = " / ".join(
        f"<strong>{p['label']}</strong>" if p["key"] == period["key"]
        else f'<a href="{p["html"].name}">{p["label"]}</a>'
        for p in PERIODS
    )
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="apple-touch-icon" sizes="180x180" href="apple-touch-icon.png">
<link rel="icon" type="image/png" sizes="32x32" href="favicon-32x32.png">
<link rel="icon" type="image/png" sizes="16x16" href="favicon-16x16.png">
<link rel="manifest" href="site.webmanifest">
<title>GitHub Trending（{period['label']}）日本語訳</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{ font-family: system-ui, -apple-system, "Hiragino Kaku Gothic ProN", sans-serif;
         max-width: 860px; margin: 0 auto; padding: 24px 16px 48px; line-height: 1.6; }}
  h1 {{ font-size: 1.5rem; }}
  .nav {{ font-size: 1.05rem; }}
  .updated {{ opacity: .75; font-size: .9rem; }}
  article {{ border: 1px solid color-mix(in srgb, currentColor 18%, transparent);
             border-radius: 10px; padding: 14px 18px; margin: 14px 0; }}
  article h2 {{ font-size: 1.1rem; margin: 0 0 6px; word-break: break-all; }}
  .rank {{ opacity: .6; }}
  .ja {{ margin: 4px 0; }}
  .orig {{ margin: 4px 0; opacity: .7; font-size: .92rem; }}
  .meta {{ margin: 6px 0 0; opacity: .75; font-size: .88rem; }}
  a {{ color: #0969da; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  @media (prefers-color-scheme: dark) {{ a {{ color: #58a6ff; }} }}
</style>
</head>
<body>
  <h1>GitHub Trending（{period['label']}）日本語訳</h1>
  <p class="nav">{nav}</p>
  <p class="updated">更新: {now:%Y-%m-%d %H:%M} JST /
    出典: <a href="{period['url']}">GitHub Trending（{period['label']}）</a> /
    翻訳: <a href="https://mymemory.translated.net/doc/spec.php">MyMemory</a><br>
    説明文の日本語訳は機械翻訳です。原文も併記しています。</p>
{chr(10).join(cards)}
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-translate", action="store_true", help="翻訳せず原文のみで生成 (動作確認用)")
    parser.add_argument("--dry-run", action="store_true", help="ファイルに書かず標準出力に出す")
    args = parser.parse_args()

    cache = {}
    if CACHE_FILE.exists():
        cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    email = os.environ.get("MYMEMORY_EMAIL", "").strip()
    if not email and not args.no_translate:
        print("警告: MYMEMORY_EMAIL 未設定。匿名上限 5,000 chars/day で実行します。", file=sys.stderr)

    now = datetime.now(JST)
    failed = 0
    quota_gone = False
    for period in PERIODS:
        repos = parse_trending(fetch(period["url"]))
        if not repos:
            print(f"{period['label']}: Trending の解析結果が空でした。HTML 構造が変わった可能性があります。",
                  file=sys.stderr)
            return 1
        print(f"取得 ({period['label']}): {len(repos)} 件")

        for repo in repos:
            if args.no_translate or quota_gone:
                # 上限到達後は API を叩かず、キャッシュにある分だけ翻訳済みとして使う
                cached = None
                if quota_gone and repo["description"]:
                    lang = detect_source_lang(repo["description"])
                    if lang is None:
                        cached = repo["description"]
                    else:
                        key = hashlib.sha256(f"{lang}|{repo['description']}".encode()).hexdigest()
                        cached = cache.get(key)
                repo["description_ja"] = cached or repo["description"] or "（説明なし）"
                if quota_gone and repo["description"] and not cached:
                    failed += 1
                continue
            try:
                repo["description_ja"], _ = translate(repo["description"], email, cache)
            except QuotaExhausted as e:
                print(f"翻訳上限に到達 ({e})。残りは原文のまま出します。", file=sys.stderr)
                quota_gone = True
                repo["description_ja"] = repo["description"] or "（説明なし）"
                failed += 1
            except Exception as e:  # 1件の失敗で全体を止めない
                print(f"翻訳失敗 {repo['full_name']}: {e}", file=sys.stderr)
                repo["description_ja"] = repo["description"] or "（説明なし）"
                failed += 1

        if args.dry_run:
            print(render(repos, now, period))
        else:
            period["md"].write_text(render(repos, now, period), encoding="utf-8")
            period["html"].write_text(render_html(repos, now, period), encoding="utf-8")
            print(f"書き込み: {period['md'].name} / {period['html'].name}")

    if failed:
        print(f"翻訳できなかった説明文: {failed} 件 (原文を掲載、次回再試行)", file=sys.stderr)
    if not args.dry_run:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                              encoding="utf-8")
        print(f"キャッシュ {len(cache)} 件")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

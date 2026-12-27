# GitHub Trending（月間）日本語訳

[GitHub Trending（月間）](https://github.com/trending?since=monthly) の各リポジトリの説明文を
[MyMemory](https://mymemory.translated.net/doc/spec.php) で日本語訳し、GitHub Actions で毎日更新します。

初回実行後に、この README が最新の月間トレンド一覧（日本語訳・原文・言語・スター数）に置き換わります。

## 仕組み

- `.github/workflows/update.yml`: 毎日 00:00 JST（15:00 UTC）に実行。手動実行（workflow_dispatch）も可
- `scripts/update_trending.py`: Trending ページを取得・解析し、説明文を MyMemory で翻訳して README を生成
- `data/translation-cache.json`: 翻訳キャッシュ。同じ説明文は再翻訳しない

## セットアップ

MyMemory は匿名だと 5,000 chars/day までで、GitHub Actions の共有 IP では上限に当たりやすいため、
連絡先メールアドレスを渡して 50,000 chars/day に上げます。

リポジトリの Settings → Secrets and variables → Actions に、以下を登録してください。

- Name: `MYMEMORY_EMAIL`
- Secret: MyMemory から連絡を受け取れるメールアドレス

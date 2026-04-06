# Instagram Daily Auto Post

Google スプレッドシートから今日の花データを読み込み、Instagram に自動投稿するスクリプトです。  
GitHub Actions の cron で毎日定時に実行されます。

---

## ディレクトリ構成

```
instagram_auto_post/
├── main.py                          # メインスクリプト
├── requirements.txt                 # Python 依存パッケージ
├── .github/
│   └── workflows/
│       └── daily_post.yml           # GitHub Actions ワークフロー
└── README.md                        # このファイル
```

---

## スプレッドシートの列構成

| 列 | 内容 | 例 |
|---|---|---|
| A | 日付 | `2026/04/06` |
| B | 花の名前 | `チューリップ` |
| C | 花言葉 | `思いやり、博愛` |
| D | 関連アドバイス | `今日は誰かに優しい言葉をかけてみましょう。` |
| E | ラッキーカラー | `赤` |
| F | 画像URL | `https://example.com/tulip.jpg` |

- 1行目はヘッダー行でも構いません（日付として解釈されないためスキップされます）。
- 日付のフォーマットは `YYYY/MM/DD` または `YYYY-MM-DD` に対応しています。
- 画像URLは **公開アクセス可能な HTTPS URL** である必要があります。

---

## セットアップ手順

### 1. Google Cloud の設定

1. [Google Cloud Console](https://console.cloud.google.com/) でプロジェクトを作成（または既存を選択）。
2. **Google Sheets API** を有効化する。
3. **サービスアカウント** を作成し、JSON キーをダウンロードする。
4. スプレッドシートをそのサービスアカウントのメールアドレスに **閲覧者** として共有する。

### 2. Instagram / Meta の設定

Instagram Graph API を利用するには **プロフェッショナルアカウント（ビジネスまたはクリエイター）** が必要です。

1. Facebook Developer Console でアプリを作成。
2. `instagram_basic`、`instagram_content_publish` 権限を取得。
3. **Instagram ビジネスアカウント ID** と **アクセストークン（長期トークン推奨）** を取得する。

> アクセストークンは60日で失効します。自動更新の仕組みを別途用意するか、定期的に手動で更新してください。

### 3. GitHub Secrets の設定

リポジトリの **Settings → Secrets and variables → Actions** に以下を登録します。

| Secret 名 | 内容 |
|---|---|
| `SPREADSHEET_ID` | スプレッドシートのID（URLの `/d/` と `/edit` の間の文字列） |
| `SHEET_NAME` | シート名（デフォルト: `Sheet1`） |
| `GOOGLE_CREDENTIALS_JSON` | サービスアカウントの JSON キーファイルの中身をまるごとペースト |
| `INSTAGRAM_ACCOUNT_ID` | Instagram ビジネスアカウントの数値ID |
| `INSTAGRAM_ACCESS_TOKEN` | Instagram Graph API のアクセストークン |

### 4. 投稿スケジュールの変更

`.github/workflows/daily_post.yml` の cron 式を編集します。

```yaml
# 例: JST 9:00（UTC 0:00）に変更する場合
- cron: "0 0 * * *"
```

### 5. 手動テスト実行

GitHub の **Actions タブ → Instagram Daily Auto Post → Run workflow** から手動実行できます。

---

## ローカルでのテスト

```bash
cd instagram_auto_post
pip install -r requirements.txt

export SPREADSHEET_ID="your_spreadsheet_id"
export SHEET_NAME="Sheet1"
export GOOGLE_CREDENTIALS_JSON="$(cat path/to/credentials.json)"
export INSTAGRAM_ACCOUNT_ID="your_account_id"
export INSTAGRAM_ACCESS_TOKEN="your_access_token"

python main.py
```

---

## トラブルシューティング

| 症状 | 原因と対処 |
|---|---|
| `今日の行が見つかりませんでした` | スプレッドシートの日付フォーマットを確認（`YYYY/MM/DD`）。スクリプト実行時のタイムゾーンは UTC なので注意。 |
| `Graph API エラー [400]` | 画像URLが公開アクセスできるか確認。JPEG または PNG 推奨。 |
| `Graph API エラー [190]` | アクセストークンの有効期限切れ。トークンを更新してください。 |
| `メディア処理がエラーになりました` | 画像URLが Instagram の要件（最小サイズ・アスペクト比）を満たしているか確認。 |

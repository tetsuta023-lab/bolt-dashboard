"""
Instagram Daily Auto Post
Google スプレッドシートから今日の行を読み込み、Instagram に自動投稿する。
"""

import os
import sys
import logging
from datetime import date

import requests
from google.oauth2 import service_account
from googleapiclient.discovery import build

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

# ── 環境変数 ──────────────────────────────────────────────
SPREADSHEET_ID = os.environ["SPREADSHEET_ID"]
SHEET_NAME = os.environ.get("SHEET_NAME", "Sheet1")
GOOGLE_CREDENTIALS_JSON = os.environ["GOOGLE_CREDENTIALS_JSON"]  # JSON文字列

INSTAGRAM_ACCOUNT_ID = os.environ["INSTAGRAM_ACCOUNT_ID"]
INSTAGRAM_ACCESS_TOKEN = os.environ["INSTAGRAM_ACCESS_TOKEN"]

GRAPH_API_VERSION = os.environ.get("GRAPH_API_VERSION", "v19.0")
GRAPH_API_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

# スプレッドシートの列インデックス（0始まり）
COL_DATE = 0
COL_FLOWER_NAME = 1
COL_HANAKOTOBA = 2
COL_ADVICE = 3
COL_LUCKY_COLOR = 4
COL_IMAGE_URL = 5


# ── Google Sheets ─────────────────────────────────────────

def get_sheets_service():
    import json
    from google.oauth2.service_account import Credentials

    creds_info = json.loads(GOOGLE_CREDENTIALS_JSON)
    scopes = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
    creds = Credentials.from_service_account_info(creds_info, scopes=scopes)
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def fetch_today_row() -> dict:
    """今日の日付に一致する行を返す。見つからなければ例外を投げる。"""
    today_str = date.today().strftime("%Y/%m/%d")
    logger.info("今日の日付: %s", today_str)

    service = get_sheets_service()
    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=SPREADSHEET_ID, range=f"{SHEET_NAME}!A:F")
        .execute()
    )
    rows = result.get("values", [])

    for row in rows:
        if not row:
            continue
        # セルの日付表記が異なる場合も吸収（2026/04/06 と 2026-04-06 など）
        cell_date = row[COL_DATE].strip().replace("-", "/")
        if cell_date == today_str:
            # 列が足りない場合は空文字で補完
            row += [""] * (COL_IMAGE_URL + 1 - len(row))
            return {
                "date": row[COL_DATE],
                "flower_name": row[COL_FLOWER_NAME],
                "hanakotoba": row[COL_HANAKOTOBA],
                "advice": row[COL_ADVICE],
                "lucky_color": row[COL_LUCKY_COLOR],
                "image_url": row[COL_IMAGE_URL],
            }

    raise ValueError(f"今日（{today_str}）の行がスプレッドシートに見つかりませんでした。")


# ── キャプション組み立て ───────────────────────────────────

def build_caption(data: dict) -> str:
    lines = [
        f"🌸 今日のお花：{data['flower_name']}",
        "",
        f"花言葉：{data['hanakotoba']}",
        "",
        f"✨ 今日のアドバイス",
        data["advice"],
        "",
    ]
    if data["lucky_color"]:
        lines += [f"🎨 ラッキーカラー：{data['lucky_color']}", ""]
    lines += [
        "#花言葉 #今日のお花 #花のある暮らし #花好きな人と繋がりたい",
        f"#{data['flower_name']}",
    ]
    return "\n".join(lines)


# ── Instagram Graph API ───────────────────────────────────

def _post(path: str, **kwargs) -> dict:
    url = f"{GRAPH_API_BASE}/{path}"
    resp = requests.post(url, **kwargs, timeout=30)
    body = resp.json()
    if not resp.ok:
        raise RuntimeError(
            f"Graph API エラー [{resp.status_code}]: {body.get('error', body)}"
        )
    return body


def create_media_container(image_url: str, caption: str) -> str:
    """メディアコンテナを作成し、creation_id を返す。"""
    logger.info("メディアコンテナ作成中...")
    body = _post(
        f"{INSTAGRAM_ACCOUNT_ID}/media",
        data={
            "image_url": image_url,
            "caption": caption,
            "access_token": INSTAGRAM_ACCESS_TOKEN,
        },
    )
    creation_id = body["id"]
    logger.info("creation_id: %s", creation_id)
    return creation_id


def wait_for_media_ready(creation_id: str, max_retries: int = 10, interval: int = 5):
    """コンテナのステータスが FINISHED になるまでポーリングする。"""
    import time

    url = f"{GRAPH_API_BASE}/{creation_id}"
    for attempt in range(1, max_retries + 1):
        resp = requests.get(
            url,
            params={
                "fields": "status_code",
                "access_token": INSTAGRAM_ACCESS_TOKEN,
            },
            timeout=30,
        )
        resp.raise_for_status()
        status = resp.json().get("status_code", "")
        logger.info("ステータス確認 (%d/%d): %s", attempt, max_retries, status)

        if status == "FINISHED":
            return
        if status == "ERROR":
            raise RuntimeError(f"メディア処理がエラーになりました (creation_id={creation_id})")

        time.sleep(interval)

    raise TimeoutError("メディアコンテナが FINISHED になりませんでした。")


def publish_media(creation_id: str) -> str:
    """メディアを公開し、投稿 ID を返す。"""
    logger.info("投稿を公開中...")
    body = _post(
        f"{INSTAGRAM_ACCOUNT_ID}/media_publish",
        data={
            "creation_id": creation_id,
            "access_token": INSTAGRAM_ACCESS_TOKEN,
        },
    )
    post_id = body["id"]
    logger.info("投稿完了！ post_id: %s", post_id)
    return post_id


# ── メイン ────────────────────────────────────────────────

def main():
    # 1. スプレッドシートから今日の行を取得
    data = fetch_today_row()
    logger.info("取得データ: %s", data)

    if not data["image_url"]:
        logger.error("画像URLが空です。投稿をスキップします。")
        sys.exit(1)

    # 2. キャプションを組み立てる
    caption = build_caption(data)
    logger.info("キャプション:\n%s", caption)

    # 3. メディアコンテナを作成
    creation_id = create_media_container(data["image_url"], caption)

    # 4. コンテナの処理完了を待つ
    wait_for_media_ready(creation_id)

    # 5. 投稿を公開
    post_id = publish_media(creation_id)
    logger.info("Instagram 投稿が完了しました。post_id=%s", post_id)


if __name__ == "__main__":
    main()

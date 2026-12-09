"""Print what the Instagram token can do, without printing anything private.

Run by the inspect workflow. The repository is public, so its Actions logs are
public too: this prints permission names, counts and yes/no answers only, never
a token, a comment, a message or a username other than the account's own.

Read-only: every call is a GET.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

VERSION = os.environ.get("META_GRAPH_API_VERSION", "v24.0")
BASE = f"https://graph.facebook.com/{VERSION}"


def get(path: str, **params: str) -> tuple[dict, str]:
    """GET a Graph API path. Returns (data, error) with error '' on success."""

    url = f"{BASE}/{path.lstrip('/')}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=25) as response:
            return json.loads(response.read().decode("utf-8")), ""
    except urllib.error.HTTPError as exc:
        try:
            error = json.loads(exc.read().decode("utf-8")).get("error", {})
            return {}, f"{error.get('type', '')} {error.get('code', '')}: {error.get('message', '')}"[:200]
        except Exception:
            return {}, f"HTTP {exc.code}"
    except Exception as exc:  # network trouble
        return {}, type(exc).__name__


def when(timestamp: int | None) -> str:
    if not timestamp:
        return "never"
    return datetime.fromtimestamp(int(timestamp), timezone.utc).strftime("%Y-%m-%d")


def main() -> int:
    token = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()
    if not token:
        print("No INSTAGRAM_ACCESS_TOKEN secret; nothing to check.")
        return 0
    app_id = os.environ.get("INSTAGRAM_APP_ID", "").strip()
    app_secret = os.environ.get("INSTAGRAM_APP_SECRET", "").strip()
    checker = f"{app_id}|{app_secret}" if app_id and app_secret else token

    debug, error = get("debug_token", input_token=token, access_token=checker)
    info = debug.get("data", {})
    if error:
        print(f"Token check: {error}")
    else:
        print(f"Token type: {info.get('type', '?')}, valid: {info.get('is_valid')}, "
              f"expires: {when(info.get('expires_at'))}, data access until: {when(info.get('data_access_expires_at'))}")
        print("Granted permissions: " + ", ".join(sorted(info.get("scopes", []))))

    ig_user_id = os.environ.get("INSTAGRAM_IG_USER_ID", "").strip()
    page_token, page_id = token, ""
    pages, error = get("me/accounts", fields="id,access_token,instagram_business_account", access_token=token)
    for page in pages.get("data", []):
        account = page.get("instagram_business_account") or {}
        if account.get("id") and (not ig_user_id or account["id"] == ig_user_id):
            ig_user_id, page_token, page_id = account["id"], page.get("access_token", token), page.get("id", "")
            break
    if not ig_user_id:
        print(f"No Instagram account found for this token ({error or 'no connected Page'}).")
        return 0
    if not page_id and info.get("type") == "PAGE":
        page_id = str(info.get("profile_id") or "")

    account, error = get(ig_user_id, fields="username,followers_count,media_count", access_token=page_token)
    print(f"Account: @{account.get('username', '?')}, followers {account.get('followers_count', '?')}, "
          f"posts {account.get('media_count', '?')}" + (f" ({error})" if error else ""))

    limit, error = get(f"{ig_user_id}/content_publishing_limit", fields="config,quota_usage", access_token=page_token)
    rows = limit.get("data") or [{}]
    print(f"Publishing quota used (24h): {rows[0].get('quota_usage', '?')} of "
          f"{(rows[0].get('config') or {}).get('quota_total', '?')}" + (f" ({error})" if error else ""))

    media, error = get(f"{ig_user_id}/media", fields="id,media_product_type,comments_count", limit="10", access_token=page_token)
    items = media.get("data", [])
    total_comments = sum(int(item.get("comments_count") or 0) for item in items)
    print(f"Last {len(items)} posts: {total_comments} comments in total" + (f" ({error})" if error else ""))
    if items:
        _comments, error = get(f"{items[0]['id']}/comments", fields="id", limit="1", access_token=page_token)
        print("Can read comments: " + ("yes" if not error else f"no ({error})"))
    if page_id:
        _threads, error = get(f"{page_id}/conversations", platform="instagram", fields="id", limit="1", access_token=page_token)
        print("Can read Instagram DMs (needed to auto-send DMs): " + ("yes" if not error else f"no ({error})"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

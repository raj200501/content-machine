"""List the account's live reels that lack the AI label (GROWTH_PLAN.md §13.1 #2).

Run it by hand, never in CI (it refuses to run when GITHUB_ACTIONS or CI is set):

    python scripts/audit_ai_label.py          # the newest 200 reels
    python scripts/audit_ai_label.py --all    # every reel on the account

Read-only: every Graph API call is a GET, and the state database is opened read-only.
Prints media IDs, dates and public permalinks; never the access token or a paging URL
(Graph's "next" links carry the token, so pages are followed by their "after" cursor).

Where Meta's API returns is_ai_generated, its answer decides. Where it does not, the
state database's record of what each post sent decides (ai_label_sent, or an older
record whose features show the label was dropped); a reel with neither is listed as
"could not be confirmed". Fixing a reel is manual: in the Instagram app, edit the post,
open Advanced settings and switch on the AI label.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PAGE_SIZE = 50
DEFAULT_LIMIT = 200
LIST_FIELDS = "id,media_type,media_product_type,timestamp,permalink"

Fetch = Callable[[str, dict], "dict | None"]


def refuse_in_ci(env: dict) -> str:
    """Why the audit will not run here ('' when it may)."""

    for name in ("GITHUB_ACTIONS", "CI"):
        if str(env.get(name, "")).strip().lower() not in {"", "0", "false"}:
            return f"{name} is set: the AI label audit only runs by hand, never in CI."
    return ""


def list_reels(fetch: Fetch, ig_user_id: str, limit: int | None) -> tuple[list[dict], bool]:
    """The account's reels, newest first, and whether the listing carried is_ai_generated.

    ``limit`` None reads every page. Raises RuntimeError when the media cannot be listed.
    """

    for fields, with_label in ((LIST_FIELDS + ",is_ai_generated", True), (LIST_FIELDS, False)):
        reels: list[dict] = []
        after = ""
        first = True
        while True:
            params = {"fields": fields, "limit": str(PAGE_SIZE)}
            if after:
                params["after"] = after
            page = fetch(f"{ig_user_id}/media", params)
            if page is None:
                if first:
                    break  # this field list was refused: try without the label field
                raise RuntimeError("Listing stopped part way (Meta did not answer a page); try again later.")
            first = False
            for item in page.get("data") or []:
                if str(item.get("media_product_type") or "").upper() == "REELS":
                    reels.append(item)
            after = str(((page.get("paging") or {}).get("cursors") or {}).get("after") or "")
            if not after or not page.get("data") or (limit is not None and len(reels) >= limit):
                break
        if not first:
            return (reels if limit is None else reels[:limit]), with_label
    raise RuntimeError("Meta did not list the account's media (check the token with scripts/check_token.py).")


def _voice_free(render_meta: dict) -> bool:
    engine = str(render_meta.get("tts_engine") or "").strip().lower()
    mode = str(render_meta.get("voice_mode") or "").strip().lower()
    return engine in {"", "none"} and mode == "none"


def db_records(db_path: Path) -> dict[str, dict]:
    """What the state database says each published reel sent, by Instagram media ID.

    Opened read-only; an absent or unreadable database gives {}.
    """

    if not db_path.exists():
        return {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return {}
    records: dict[str, dict] = {}
    try:
        rows = conn.execute(
            "SELECT p.instagram_media_id, p.metadata_json, r.metadata_json FROM published_posts p "
            "LEFT JOIN publish_jobs j ON j.id = p.publish_job_id "
            "LEFT JOIN render_jobs r ON r.id = j.render_job_id"
        ).fetchall()
    except sqlite3.Error:
        rows = []
    finally:
        conn.close()
    for media_id, post_json, render_json in rows:
        if not media_id:
            continue
        try:
            post = json.loads(post_json or "{}")
        except ValueError:
            post = {}
        try:
            render = json.loads(render_json or "{}")
        except ValueError:
            render = {}
        render_meta = {**render, **(render.get("metadata") or {})} if isinstance(render, dict) else {}
        features = post.get("features") if isinstance(post.get("features"), dict) else {}
        if isinstance(post.get("ai_label_sent"), bool):
            sent = post["ai_label_sent"]
        elif "ai_label" in (features.get("dropped") or []):
            sent = False
        else:
            sent = None  # an older record: it does not say
        records[str(media_id)] = {"sent": sent, "voice_free": _voice_free(render_meta) if render_meta else False}
    return records


def classify(reels: list[dict], records: dict[str, dict], api_has_field: bool) -> dict[str, list[dict]]:
    """Split reels into "lacking" (no AI label), "unconfirmed" and "labelled"."""

    groups: dict[str, list[dict]] = {"lacking": [], "unconfirmed": [], "labelled": []}
    for reel in reels:
        record = records.get(str(reel.get("id")), {})
        entry = {
            "id": str(reel.get("id")),
            "timestamp": str(reel.get("timestamp") or ""),
            "permalink": str(reel.get("permalink") or ""),
            "voice_free": bool(record.get("voice_free")),
        }
        value = reel.get("is_ai_generated") if api_has_field else None
        if isinstance(value, str):
            value = {"true": True, "false": False}.get(value.strip().lower())
        if isinstance(value, bool):
            entry["source"] = "Meta"
            groups["labelled" if value else "lacking"].append(entry)
        elif record.get("sent") is not None:
            entry["source"] = "state database"
            groups["labelled" if record["sent"] else "lacking"].append(entry)
        else:
            entry["source"] = "none"
            groups["unconfirmed"].append(entry)
    return groups


def report(groups: dict[str, list[dict]], api_has_field: bool) -> str:
    lines = []
    if not api_has_field:
        lines.append("Meta's media listing does not return is_ai_generated: answers come from the state database.")
    for key, title in (("lacking", "Reels without the AI label"), ("unconfirmed", "Reels that could not be confirmed")):
        lines.append(f"\n{title} ({len(groups[key])}):")
        for entry in groups[key]:
            note = "  (voice-free: the label is optional)" if entry["voice_free"] else ""
            lines.append(f"  {entry['timestamp'][:10]}  {entry['id']}  {entry['permalink']}  [{entry['source']}]{note}")
        if not groups[key]:
            lines.append("  none")
    total = sum(len(group) for group in groups.values())
    lines.append(
        f"\nSummary: {total} reels checked, {len(groups['labelled'])} labelled, "
        f"{len(groups['lacking'])} without the label, {len(groups['unconfirmed'])} unconfirmed."
    )
    if groups["lacking"]:
        lines.append("To fix one: open it in the Instagram app, Edit > Advanced settings > AI label.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--all", action="store_true", help="check every reel, not just the newest 200")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="how many of the newest reels to check")
    args = parser.parse_args(argv)
    refusal = refuse_in_ci(dict(os.environ))
    if refusal:
        print(refusal)
        return 2

    from app.config import Settings
    from app.publishing.instagram_meta import InstagramMetaPublisher

    settings = Settings()
    if not settings.instagram_access_token:
        print("No INSTAGRAM_ACCESS_TOKEN: nothing to audit.")
        return 1
    publisher = InstagramMetaPublisher(settings)
    try:
        _token, ig_user_id = publisher.publish_credentials()
    except Exception as exc:  # the message never carries the token (see MetaAPIError)
        print(f"Could not resolve the Instagram account: {type(exc).__name__}")
        return 1

    def fetch(path: str, params: dict) -> dict | None:
        return publisher._read_once(path, "ai label audit", timeout=20, **params)

    try:
        reels, api_has_field = list_reels(fetch, ig_user_id, None if args.all else max(1, args.limit))
    except RuntimeError as exc:
        print(str(exc))
        return 1
    groups = classify(reels, db_records(Path(settings.database_path)), api_has_field)
    print(report(groups, api_has_field))
    return 0


if __name__ == "__main__":
    sys.exit(main())

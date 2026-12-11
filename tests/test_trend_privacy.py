"""Another account's caption is read only to tag its topics: it never stays in the public
state DB, the weekly report, the logs or a model prompt."""

from datetime import datetime, timezone
from pathlib import Path

from app.config import Settings
from app.db import Database
from app.publishing import trends
from app.writing import library_growth

SENTINEL = "SENTINEL-CAPTION-zq81 interview prep tips"


def _db(tmp_path: Path) -> Database:
    db = Database(tmp_path / "state.db", settings=Settings(_env_file=None, database_path=tmp_path / "state.db"))
    db.init_db()
    return db


def test_stored_captions_are_cleared_and_never_reach_a_prompt_or_report(tmp_path: Path) -> None:
    db = _db(tmp_path)
    trends._ensure_table(db)
    now = datetime.now(timezone.utc).isoformat()
    with db.connect() as conn:  # a row stored before the rule
        conn.execute("INSERT INTO trend_posts VALUES ('p1', 'acct', ?, 90, 9, 1000, 3.0, 'interview', 'REELS', ?, ?)",
                     (SENTINEL, now, now))
    rows = trends.top_outperformers(db, limit=5)  # any trends read clears old captions
    assert rows and all(row["caption"] == "" for row in rows)
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM trend_posts WHERE caption <> ''").fetchone()[0] == 0
    assert library_growth._trend_topics(rows) == ["interview (1 posts)"]
    assert SENTINEL not in " ".join(library_growth._trend_topics(rows))

    from app.workflows.weekly_report import _learning_section

    with db.connect() as conn:  # even a caption written by old code is never printed
        conn.execute("UPDATE trend_posts SET caption = ?", (SENTINEL,))
    monkey = trends._ensure_table
    trends._ensure_table = lambda db: None  # skip the clean-up, to test the report itself
    try:
        text = "\n".join(_learning_section(db))
    finally:
        trends._ensure_table = monkey
    assert "@acct" in text and SENTINEL not in text


def test_collect_trends_tags_topics_without_keeping_the_caption(tmp_path: Path, monkeypatch) -> None:
    db = _db(tmp_path)
    settings = Settings(_env_file=None, database_path=tmp_path / "state.db", dry_run=False,
                        instagram_access_token="token", instagram_ig_user_id="1")
    from app.publishing.instagram_meta import InstagramMetaPublisher

    media = [{"caption": f"{SENTINEL} {i}", "like_count": 10 * (i + 1), "comments_count": 1, "media_type": "VIDEO",
              "media_product_type": "REELS", "timestamp": datetime.now(timezone.utc).isoformat(),
              "permalink": f"https://example.invalid/p/{i}"} for i in range(4)]
    monkeypatch.setattr(trends, "WATCHLIST", ["acct"])
    monkeypatch.setattr(InstagramMetaPublisher, "publish_credentials", lambda self: ("token", "1"))
    monkeypatch.setattr(InstagramMetaPublisher, "_request", lambda self, method, path, **kw: {
        "business_discovery": {"followers_count": 1000, "media": {"data": media}}})
    stats = trends.collect_trends(db, settings)
    assert stats["posts"] == 4
    with db.connect() as conn:
        stored = conn.execute("SELECT caption, topics FROM trend_posts").fetchall()
    assert stored and all(caption == "" for caption, _topics in stored)
    assert any("interview" in topics for _caption, topics in stored)

from datetime import datetime, timezone
from pathlib import Path

from app.db import Database
from app.planning.taxonomy import scaled_daily_buckets
from app.publishing.insights import _values, category_weights


def test_insight_values_parse_both_shapes() -> None:
    payload = {"data": [{"name": "reach", "values": [{"value": 120}]}, {"name": "shares", "total_value": {"value": 7}}]}
    assert _values(payload) == {"reach": 120.0, "shares": 7.0}


def test_weights_reward_sends_and_saves_but_stay_bounded(tmp_path: Path) -> None:
    db = Database(tmp_path / "db.sqlite")
    db.init_db()
    now = datetime.now(timezone.utc).isoformat()
    for i in range(3):
        db.upsert_post_insights({"instagram_media_id": f"a{i}", "category": "openings_job_alert", "fetched_at": now,
                                 "reach": 1000, "shares": 60, "saved": 40, "likes": 50, "raw_json": "{}"})
        db.upsert_post_insights({"instagram_media_id": f"b{i}", "category": "interview_prep", "fetched_at": now,
                                 "reach": 1000, "shares": 2, "saved": 5, "likes": 20, "raw_json": "{}"})
    weights = category_weights(db)
    assert weights["openings_job_alert"] > 1 > weights["interview_prep"]
    assert 0.6 <= weights["interview_prep"] and weights["openings_job_alert"] <= 1.6
    boosted = scaled_daily_buckets(5, weights)
    assert sum(boosted.values()) == 5
    assert boosted["openings_job_alert"] >= scaled_daily_buckets(5)["openings_job_alert"]


def test_no_weights_without_enough_data(tmp_path: Path) -> None:
    db = Database(tmp_path / "db.sqlite")
    db.init_db()
    assert category_weights(db) == {}


def test_generated_share_starts_even_and_has_bounds(tmp_path: Path) -> None:
    from app.publishing.insights import generated_share, hook_examples

    db = Database(tmp_path / "db.sqlite")
    db.init_db()
    assert generated_share(db) == 0.5
    assert hook_examples(db) == ([], [])


def test_one_carousel_no_longer_strips_reel_metrics(monkeypatch, tmp_path: Path) -> None:
    from app.config import Settings
    from app.publishing import insights
    from app.publishing.instagram_meta import InstagramMetaPublisher, MetaAPIError

    db = Database(tmp_path / "db.sqlite")
    db.init_db()
    posts = [
        {"instagram_media_id": "reel_new", "script_id": None, "category": "x"},
        {"instagram_media_id": "carousel", "script_id": None, "category": "x", "format": "carousel"},
        {"instagram_media_id": "reel_old", "script_id": None, "category": "x"},
    ]
    monkeypatch.setattr(db, "posts_for_insights", lambda days: posts)
    monkeypatch.setattr(InstagramMetaPublisher, "publish_credentials", lambda self: ("token", "123"))
    asked: list[tuple[str, str]] = []

    def fake_request(self, method, path, **kwargs):
        media_id = path.split("/")[0]
        metrics = kwargs["params"]["metric"]
        asked.append((media_id, metrics))
        if media_id == "carousel" and "views" in metrics:
            raise MetaAPIError("Meta API 400 on carousel/insights: OAuthException 100: (#100) metric not supported", code=100)
        data = [{"name": name, "values": [{"value": 50}]} for name in metrics.split(",")]
        return {"data": data}

    monkeypatch.setattr(InstagramMetaPublisher, "_request", fake_request)
    settings = Settings(dry_run=False, instagram_access_token="token", database_path=tmp_path / "db.sqlite")
    stats = insights.collect_insights(db, settings)

    assert stats["updated"] == 3
    assert [m for media, m in asked if media == "reel_old"] == [insights.FULL_METRICS]
    with db.connect() as conn:
        rows = dict(conn.execute("SELECT instagram_media_id, skip_rate FROM post_insights").fetchall())
    assert rows["reel_new"] == 50 and rows["reel_old"] == 50 and rows["carousel"] is None


def test_missing_insights_permission_stops_the_run(monkeypatch, tmp_path: Path) -> None:
    from app.config import Settings
    from app.publishing import insights
    from app.publishing.instagram_meta import InstagramMetaPublisher, MetaAPIError

    db = Database(tmp_path / "db.sqlite")
    db.init_db()
    monkeypatch.setattr(db, "posts_for_insights", lambda days: [{"instagram_media_id": "a"}, {"instagram_media_id": "b"}])
    monkeypatch.setattr(InstagramMetaPublisher, "publish_credentials", lambda self: ("token", "123"))
    calls = []

    def refuse(self, method, path, **kwargs):
        calls.append(path)
        raise MetaAPIError("Meta API 403 on a/insights: OAuthException 10: Application does not have permission")

    monkeypatch.setattr(InstagramMetaPublisher, "_request", refuse)
    settings = Settings(dry_run=False, instagram_access_token="token", database_path=tmp_path / "db.sqlite")
    stats = insights.collect_insights(db, settings)
    assert stats["skipped"] == 2 and stats["updated"] == 0
    assert len(calls) == 1


def _collect_with(monkeypatch, tmp_path: Path, posts: list[dict], respond):
    from app.config import Settings
    from app.publishing import insights
    from app.publishing.instagram_meta import InstagramMetaPublisher

    db = Database(tmp_path / "db.sqlite")
    db.init_db()
    monkeypatch.setattr(db, "posts_for_insights", lambda days: posts)
    monkeypatch.setattr(InstagramMetaPublisher, "publish_credentials", lambda self: ("token", "123"))
    asked: list[tuple[str, str]] = []

    def fake_request(self, method, path, **kwargs):
        media_id, metrics = path.split("/")[0], kwargs["params"]["metric"]
        asked.append((media_id, metrics))
        return respond(media_id, metrics)

    monkeypatch.setattr(InstagramMetaPublisher, "_request", fake_request)
    settings = Settings(dry_run=False, instagram_access_token="token", database_path=tmp_path / "db.sqlite")
    return insights.collect_insights(db, settings), asked


def test_an_unknown_metric_costs_one_extra_call_per_run_not_per_post(monkeypatch, tmp_path: Path) -> None:
    from app.publishing.instagram_meta import MetaAPIError

    posts = [{"instagram_media_id": f"r{i}"} for i in range(20)]

    def respond(media_id, metrics):
        if "reels_skip_rate" in metrics:
            raise MetaAPIError("Meta API 400 on x/insights: OAuthException 100: (#100) metric[7] must be one of ...", code=100)
        return {"data": [{"name": "reach", "values": [{"value": 5}]}]}

    stats, asked = _collect_with(monkeypatch, tmp_path, posts, respond)
    assert stats["updated"] == 20
    assert len(asked) == 21


def test_throttling_stops_the_run(monkeypatch, tmp_path: Path) -> None:
    from app.publishing.instagram_meta import MetaAPIError

    posts = [{"instagram_media_id": f"r{i}"} for i in range(10)]

    def respond(media_id, metrics):
        if media_id == "r2":
            raise MetaAPIError("Meta API 400 on r2/insights: OAuthException 4: Application request limit reached", code=4)
        return {"data": [{"name": "reach", "values": [{"value": 5}]}]}

    stats, asked = _collect_with(monkeypatch, tmp_path, posts, respond)
    assert stats["rate_limited"] == 1 and stats["updated"] == 2 and stats["skipped"] == 8
    assert len(asked) == 3


def test_a_deleted_post_does_not_downgrade_later_reels(monkeypatch, tmp_path: Path) -> None:
    from app.publishing import insights
    from app.publishing.instagram_meta import MetaAPIError

    posts = [{"instagram_media_id": "gone"}, {"instagram_media_id": "r1"}]

    def respond(media_id, metrics):
        if media_id == "gone":
            raise MetaAPIError("Meta API 400 on gone/insights: OAuthException 100: Unsupported get request. Object does not exist", code=100)
        return {"data": [{"name": "reach", "values": [{"value": 5}]}]}

    stats, asked = _collect_with(monkeypatch, tmp_path, posts, respond)
    assert stats["updated"] == 1 and stats["skipped"] == 1
    assert asked == [("gone", insights.FULL_METRICS), ("r1", insights.FULL_METRICS)]

from pathlib import Path
from types import SimpleNamespace

from app.config import Settings
from app.publishing.instagram_meta import InstagramMetaPublisher


class DummyResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload
        self.status_code = 200

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        return None


def test_instagram_meta_publish_flow(monkeypatch, tmp_path: Path) -> None:
    settings = Settings(
        dry_run=False,
        instagram_access_token="token",
        instagram_ig_user_id="123",
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
        database_path=tmp_path / "db.sqlite",
        media_staging_dir=tmp_path / "output" / "published" / "staged",
        public_media_base_url="https://cdn.example.com",
        turso_database_url="",
        turso_auth_token="",
    )
    settings.ensure_directories()
    publisher = InstagramMetaPublisher(settings)
    render_path = tmp_path / "sample.mp4"
    render_path.write_bytes(b"video")

    calls = []

    def fake_request(method: str, url: str, timeout: int, **kwargs):
        calls.append((method, url, kwargs))
        if url.endswith("/123/media"):
            return DummyResponse({"id": "creation_1"})
        if url.endswith("/creation_1"):
            return DummyResponse({"status_code": "FINISHED"})
        if url.endswith("/123/media_publish"):
            return DummyResponse({"id": "media_1"})
        if url.endswith("/media_1"):
            return DummyResponse({"is_ai_generated": True, "id": "media_1"})
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(publisher.session, "request", fake_request)
    result = publisher.publish_reel(render_path, "caption", "sample reel")

    assert result["creation_id"] == "creation_1"
    assert result["instagram_media_id"] == "media_1"
    assert len(calls) == 4  # container, status, publish, then the AI label read-back
    assert calls[0][2]["data"]["video_url"] == "https://cdn.example.com/reels/sample-reel.mp4"
    assert calls[0][2]["data"]["is_ai_generated"] == "true"
    assert calls[3][0] == "GET" and calls[3][2]["params"]["fields"] == "is_ai_generated"
    assert result["ai_label_sent"] is True and result["ai_label_read"] is True


def test_instagram_meta_r2_stage_and_cleanup(monkeypatch, tmp_path: Path) -> None:
    uploaded = []
    deleted = []

    class DummyS3Client:
        def upload_file(self, filename, bucket, key, ExtraArgs=None):
            uploaded.append((filename, bucket, key, ExtraArgs))

        def delete_object(self, Bucket, Key):
            deleted.append((Bucket, Key))

    settings = Settings(
        dry_run=False,
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
        database_path=tmp_path / "db.sqlite",
        media_staging_dir=tmp_path / "output" / "published" / "staged",
        public_media_base_url="https://media.example.com",
        r2_account_id="acct",
        r2_access_key_id="key",
        r2_secret_access_key="secret",
        r2_bucket="careerstacked-media",
        turso_database_url="",
        turso_auth_token="",
    )
    settings.ensure_directories()
    publisher = InstagramMetaPublisher(settings)
    monkeypatch.setattr(
        "app.publishing.instagram_meta._load_boto3",
        lambda: SimpleNamespace(client=lambda *args, **kwargs: DummyS3Client()),
    )

    render_path = tmp_path / "sample.mp4"
    render_path.write_bytes(b"video")

    staged_path, media_url, object_key = publisher.stage_media(render_path, "Sample Reel")
    assert staged_path.exists()
    assert staged_path == settings.media_staging_dir / "reels" / "sample-reel.mp4"
    assert media_url == "https://media.example.com/reels/sample-reel.mp4"
    assert object_key == "reels/sample-reel.mp4"
    assert uploaded and uploaded[0][0] == str(staged_path)
    assert uploaded[0][1] == "careerstacked-media"
    assert uploaded[0][2] == "reels/sample-reel.mp4"

    publisher.cleanup_staged_media(staged_path, object_key)
    assert not staged_path.exists()
    assert deleted == [("careerstacked-media", "reels/sample-reel.mp4")]


def test_instagram_meta_discovers_connected_accounts(monkeypatch, tmp_path: Path) -> None:
    settings = Settings(
        instagram_access_token="token",
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
        database_path=tmp_path / "db.sqlite",
        media_staging_dir=tmp_path / "output" / "published" / "staged",
        turso_database_url="",
        turso_auth_token="",
    )
    publisher = InstagramMetaPublisher(settings)

    def fake_request(method: str, url: str, timeout: int, **kwargs):
        assert method == "GET"
        assert url.endswith("/me/accounts")
        assert kwargs["params"]["access_token"] == "token"
        return DummyResponse(
            {
                "data": [
                    {
                        "id": "page_1",
                        "name": "Career Page",
                        "instagram_business_account": {
                            "id": "ig_1",
                            "username": "careerstacked",
                            "account_type": "BUSINESS",
                        },
                    },
                    {"id": "page_2", "name": "No Instagram"},
                ]
            }
        )

    monkeypatch.setattr(publisher.session, "request", fake_request)

    accounts = publisher.connected_instagram_accounts()

    assert accounts == [
        {
            "page_id": "page_1",
            "page_name": "Career Page",
            "instagram_ig_user_id": "ig_1",
            "username": "careerstacked",
            "account_type": "BUSINESS",
        }
    ]


def test_exchange_for_long_lived_token_returns_page_token(monkeypatch, tmp_path: Path) -> None:
    settings = Settings(
        instagram_access_token="short",
        instagram_app_id="app",
        instagram_app_secret="secret",
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
        database_path=tmp_path / "db.sqlite",
        turso_database_url="",
        turso_auth_token="",
    )
    publisher = InstagramMetaPublisher(settings)

    def fake_request(method: str, url: str, timeout: int, **kwargs):
        if url.endswith("/oauth/access_token"):
            assert kwargs["params"]["fb_exchange_token"] == "short"
            return DummyResponse({"access_token": "long"})
        if url.endswith("/me/accounts"):
            assert kwargs["params"]["access_token"] == "long"
            return DummyResponse(
                {
                    "data": [
                        {"id": "p0", "name": "No IG", "access_token": "nope"},
                        {
                            "id": "p1",
                            "name": "Page",
                            "access_token": "page-token",
                            "instagram_business_account": {"id": "ig1", "username": "handle"},
                        },
                    ]
                }
            )
        raise AssertionError(url)

    monkeypatch.setattr(publisher.session, "request", fake_request)
    result = publisher.exchange_for_long_lived_token()
    assert result["page_token"] == "page-token"
    assert result["instagram_ig_user_id"] == "ig1"


def test_meta_errors_include_message(monkeypatch, tmp_path: Path) -> None:
    import pytest

    from app.publishing.instagram_meta import MetaAPIError

    settings = Settings(instagram_access_token="t", instagram_ig_user_id="1", turso_database_url="", turso_auth_token="")
    publisher = InstagramMetaPublisher(settings)

    class ErrorResponse(DummyResponse):
        def __init__(self) -> None:
            super().__init__({"error": {"type": "OAuthException", "code": 190, "message": "Token expired"}})
            self.status_code = 400

    monkeypatch.setattr(publisher.session, "request", lambda *a, **k: ErrorResponse())
    with pytest.raises(MetaAPIError, match="Token expired"):
        publisher.create_media_container("https://x/y.mp4", "c")


def test_publish_resolves_page_token_from_user_token(monkeypatch, tmp_path: Path) -> None:
    settings = Settings(
        dry_run=False,
        instagram_access_token="user_token",
        instagram_ig_user_id="",
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
        database_path=tmp_path / "db.sqlite",
        media_staging_dir=tmp_path / "output" / "published" / "staged",
        public_media_base_url="https://cdn.example.com",
        turso_database_url="",
        turso_auth_token="",
    )
    settings.ensure_directories()
    publisher = InstagramMetaPublisher(settings)
    render_path = tmp_path / "sample.mp4"
    render_path.write_bytes(b"video")
    calls = []

    def fake_request(method: str, url: str, timeout: int, **kwargs):
        calls.append((method, url, kwargs))
        if url.endswith("/me/accounts"):
            return DummyResponse(
                {
                    "data": [
                        {"id": "p0", "name": "No IG", "access_token": "page_no_ig"},
                        {
                            "id": "p1",
                            "name": "Careerstacked",
                            "access_token": "page_token",
                            "instagram_business_account": {"id": "ig_42", "username": "careerstacked"},
                        },
                    ]
                }
            )
        if url.endswith("/ig_42/media"):
            return DummyResponse({"id": "creation_1"})
        if url.endswith("/creation_1"):
            return DummyResponse({"status_code": "FINISHED"})
        if url.endswith("/ig_42/media_publish"):
            return DummyResponse({"id": "media_1"})
        raise AssertionError(f"unexpected call {method} {url}")

    monkeypatch.setattr(publisher.session, "request", fake_request)
    result = publisher.publish_reel(render_path, "caption", "slug")

    assert result["instagram_media_id"] == "media_1"
    me_calls = [c for c in calls if c[1].endswith("/me/accounts")]
    assert len(me_calls) == 1  # looked up once, then cached
    assert me_calls[0][2]["params"]["access_token"] == "user_token"
    publish_calls = [c for c in calls if not c[1].endswith("/me/accounts")]
    for method, _, kwargs in publish_calls:
        sent = kwargs.get("data") or kwargs.get("params")
        assert sent["access_token"] == "page_token"


def _live_settings(tmp_path: Path, **extra) -> Settings:
    return Settings(
        dry_run=False,
        instagram_access_token="page_token",
        instagram_ig_user_id="ig_1",
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
        database_path=tmp_path / "db.sqlite",
        media_staging_dir=tmp_path / "output" / "published" / "staged",
        public_media_base_url="https://cdn.example.com",
        turso_database_url="",
        turso_auth_token="",
        **extra,
    )


def test_rejected_optional_fields_never_block_the_post(monkeypatch, tmp_path: Path) -> None:
    publisher = InstagramMetaPublisher(_live_settings(tmp_path, label_ai_generated=True))  # label optional on voice-free reels
    sent = []

    class ErrorResponse(DummyResponse):
        def __init__(self) -> None:
            super().__init__({"error": {"type": "OAuthException", "code": 100, "message": "Invalid parameter"}})
            self.status_code = 400

    def fake_request(method: str, url: str, timeout: int, **kwargs):
        data = kwargs.get("data") or {}
        sent.append(dict(data))
        if "is_ai_generated" in data or "thumb_offset" in data:
            return ErrorResponse()
        return DummyResponse({"id": "creation_9"})

    monkeypatch.setattr(publisher.session, "request", fake_request)
    # A voice-free reel: the AI label is optional and goes like any other refused field.
    assert publisher.create_media_container(
        "https://cdn.example.com/v.mp4", "caption", thumb_offset_ms=3000, ai_label_required=False
    ) == "creation_9"
    assert "is_ai_generated" in sent[0] and sent[0]["thumb_offset"] == "3000"
    assert "is_ai_generated" not in sent[-1] and sent[-1]["media_type"] == "REELS"

    # A voiced reel (the default): the label is pinned, so a refusal of it blocks the post.
    import pytest

    from app.publishing.instagram_meta import PinnedFieldRefused

    sent.clear()
    with pytest.raises(PinnedFieldRefused):
        publisher.create_media_container("https://cdn.example.com/v.mp4", "caption", thumb_offset_ms=3000)
    assert all("is_ai_generated" in body for body in sent)
    assert "thumb_offset" not in sent[-1]  # the other optional field still went first


def test_trial_reels_wait_for_follower_threshold(monkeypatch, tmp_path: Path) -> None:
    publisher = InstagramMetaPublisher(_live_settings(tmp_path))
    monkeypatch.setattr(publisher.session, "request", lambda method, url, timeout, **kw: DummyResponse({"followers_count": 40}))
    assert publisher.use_trial_reel("interview_prep") is False
    publisher._followers = 450
    assert publisher.use_trial_reel("interview_prep") is True
    assert publisher.use_trial_reel("openings_job_alert") is False  # job alerts always go to followers too


def _direct_settings(tmp_path: Path, **overrides) -> Settings:
    values = dict(
        dry_run=False,
        instagram_access_token="token",
        instagram_ig_user_id="123",
        output_dir=tmp_path / "output",
        assets_dir=tmp_path / "assets",
        database_path=tmp_path / "db.sqlite",
        media_staging_dir=tmp_path / "output" / "published" / "staged",
        public_media_base_url="",
        instagram_upload_mode="resumable",
        turso_database_url="",
        turso_auth_token="",
    )
    values.update(overrides)
    settings = Settings(**values)
    settings.ensure_directories()
    return settings


class UploadResponse(DummyResponse):
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        super().__init__(payload)
        self.status_code = status_code


def test_reels_upload_directly_when_there_is_no_public_url(monkeypatch, tmp_path: Path) -> None:
    settings = _direct_settings(tmp_path)
    assert settings.publish_ready and settings.direct_upload
    publisher = InstagramMetaPublisher(settings)
    render_path = tmp_path / "sample.mp4"
    render_path.write_bytes(b"0123456789")

    calls, uploads = [], []

    def fake_request(method: str, url: str, timeout: int, **kwargs):
        calls.append((method, url, kwargs))
        if url.endswith("/123/media"):
            return DummyResponse({"id": "c1", "uri": "https://rupload.facebook.com/ig-api-upload/v24.0/c1"})
        if url.endswith("/c1"):
            return DummyResponse({"status_code": "FINISHED"})
        if url.endswith("/123/media_publish"):
            return DummyResponse({"id": "media_9"})
        raise AssertionError(f"Unexpected URL: {url}")

    def fake_post(url: str, headers: dict, data, timeout: int):
        uploads.append((url, dict(headers), data.read()))
        return UploadResponse({"success": True, "message": "Upload successful."})

    monkeypatch.setattr(publisher.session, "request", fake_request)
    monkeypatch.setattr(publisher.session, "post", fake_post)
    result = publisher.publish_reel(render_path, "caption", "direct reel", thumb_offset_ms=1200)

    assert result["instagram_media_id"] == "media_9"
    assert result["upload"] == "resumable"
    container = calls[0][2]["data"]
    assert container["upload_type"] == "resumable" and container["media_type"] == "REELS"
    assert "video_url" not in container and container["thumb_offset"] == "1200"
    url, headers, body = uploads[0]
    assert url == "https://rupload.facebook.com/ig-api-upload/v24.0/c1"
    assert headers == {"Authorization": "OAuth token", "offset": "0", "file_size": "10"}
    assert body == b"0123456789"


def test_direct_upload_resumes_from_the_bytes_meta_already_has(monkeypatch, tmp_path: Path) -> None:
    settings = _direct_settings(tmp_path)
    publisher = InstagramMetaPublisher(settings)
    render_path = tmp_path / "sample.mp4"
    render_path.write_bytes(b"0123456789")
    monkeypatch.setattr("app.publishing.instagram_meta.time.sleep", lambda _s: None)

    def fake_request(method: str, url: str, timeout: int, **kwargs):
        if url.endswith("/c1"):
            return DummyResponse({"video_status": {"uploading_phase": {"status": "in_progress", "bytes_transferred": 4}}})
        raise AssertionError(f"Unexpected URL: {url}")

    sent = []

    def flaky_post(url: str, headers: dict, data, timeout: int):
        sent.append((headers["offset"], data.read()))
        if len(sent) == 1:
            import requests

            raise requests.ConnectionError("connection reset")
        return UploadResponse({"success": True})

    monkeypatch.setattr(publisher.session, "request", fake_request)
    monkeypatch.setattr(publisher.session, "post", flaky_post)
    publisher.upload_video_bytes("c1", "https://rupload.facebook.com/ig-api-upload/v24.0/c1", render_path)
    assert sent == [("0", b"0123456789"), ("4", b"456789")]


def test_direct_upload_refusal_raises(monkeypatch, tmp_path: Path) -> None:
    import pytest

    from app.publishing.instagram_meta import MetaAPIError

    settings = _direct_settings(tmp_path)
    publisher = InstagramMetaPublisher(settings)
    render_path = tmp_path / "sample.mp4"
    render_path.write_bytes(b"0123456789")
    refusal = {"debug_info": {"retriable": False, "type": "ProcessingFailedError", "message": "bad"}}
    monkeypatch.setattr(publisher.session, "post", lambda *a, **k: UploadResponse(refusal, 400))
    with pytest.raises(MetaAPIError, match="ProcessingFailedError"):
        publisher.upload_video_bytes("c1", "https://rupload.facebook.com/ig-api-upload/v24.0/c1", render_path)


def test_resumable_container_drops_rejected_optional_fields(monkeypatch, tmp_path: Path) -> None:
    from app.publishing.instagram_meta import MetaAPIError

    settings = _direct_settings(tmp_path, label_ai_generated=True)
    publisher = InstagramMetaPublisher(settings)
    bodies = []

    def fake_request(method: str, url: str, timeout: int, **kwargs):
        bodies.append(dict(kwargs["data"]))
        if "is_ai_generated" in kwargs["data"]:
            raise MetaAPIError("Meta API 400 on 123/media: OAuthException 100: Invalid parameter")
        return {"id": "c2"}

    monkeypatch.setattr(publisher, "_request", lambda method, path, **kw: fake_request(method, path, 0, **kw))
    # A voice-free reel: the refused AI label is dropped like any optional field.
    container_id, uri = publisher.create_resumable_container("caption", 900, ai_label_required=False)
    assert container_id == "c2"
    assert uri == "https://rupload.facebook.com/ig-api-upload/v24.0/c2"
    assert len(bodies) == 2 and "thumb_offset" not in bodies[1]

    # A voiced reel keeps the label: refused with nothing else optional left, nothing is opened.
    import pytest

    from app.publishing.instagram_meta import PinnedFieldRefused

    bodies.clear()
    with pytest.raises(PinnedFieldRefused):
        publisher.create_resumable_container("caption", 900)
    assert len(bodies) == 2 and all(body.get("is_ai_generated") == "true" for body in bodies)


def test_carousels_wait_for_a_public_url(monkeypatch, tmp_path: Path) -> None:
    import pytest

    settings = _direct_settings(tmp_path)
    publisher = InstagramMetaPublisher(settings)

    def no_calls(*args, **kwargs):
        raise AssertionError("no API call expected")

    monkeypatch.setattr(publisher.session, "request", no_calls)
    with pytest.raises(RuntimeError, match="public media URL"):
        publisher.publish_carousel([tmp_path / "a.jpg", tmp_path / "b.jpg"], "caption", "roundup")


def test_url_mode_is_unchanged_without_a_tunnel(tmp_path: Path) -> None:
    settings = _direct_settings(tmp_path, instagram_upload_mode="url")
    assert not settings.direct_upload
    assert not settings.publish_ready
    tunnel = _direct_settings(tmp_path, public_media_base_url="https://x.trycloudflare.com")
    assert tunnel.publish_ready and not tunnel.direct_upload  # a working tunnel always wins


def test_errors_never_carry_the_access_token(monkeypatch, tmp_path: Path) -> None:
    import pytest
    import requests

    settings = _direct_settings(tmp_path)
    publisher = InstagramMetaPublisher(settings)

    class ServerError:
        status_code = 500
        text = "oops"

        def json(self):
            return {"error": {"type": "OAuthException", "code": 2, "message": "Service temporarily unavailable"}}

    once = getattr(InstagramMetaPublisher._request, "__wrapped__", InstagramMetaPublisher._request)  # skip retries
    monkeypatch.setattr(publisher.session, "request", lambda *a, **k: ServerError())
    with pytest.raises(requests.RequestException) as caught:
        once(publisher, "GET", "c1", params={"access_token": "SECRET_TOKEN_123"})
    assert "SECRET_TOKEN_123" not in str(caught.value) and "500" in str(caught.value)

    def boom(method, url, **kwargs):
        raise requests.ConnectionError(f"Max retries exceeded with url: {url}?access_token=SECRET_TOKEN_123")

    monkeypatch.setattr(publisher.session, "request", boom)
    with pytest.raises(requests.ConnectionError) as caught:
        once(publisher, "GET", "c1", params={"access_token": "SECRET_TOKEN_123"})
    assert "SECRET_TOKEN_123" not in str(caught.value)


def test_complete_upload_is_not_resent(monkeypatch, tmp_path: Path) -> None:
    import requests

    settings = _direct_settings(tmp_path)
    publisher = InstagramMetaPublisher(settings)
    render_path = tmp_path / "sample.mp4"
    render_path.write_bytes(b"0123456789")
    monkeypatch.setattr("app.publishing.instagram_meta.time.sleep", lambda _s: None)
    posts = []

    def cut_off(url, headers, data, timeout):
        posts.append(headers["offset"])
        raise requests.ConnectionError("reply lost")

    monkeypatch.setattr(publisher.session, "post", cut_off)
    monkeypatch.setattr(publisher, "_uploaded_bytes", lambda container_id: 10)
    publisher.upload_video_bytes("c1", "https://rupload.facebook.com/ig-api-upload/v24.0/c1", render_path)
    assert posts == ["0"]  # Meta reports all 10 bytes, so nothing is sent again


def test_resumable_container_leaves_out_trial_params(monkeypatch, tmp_path: Path) -> None:
    settings = _direct_settings(tmp_path)
    publisher = InstagramMetaPublisher(settings)
    bodies = []
    monkeypatch.setattr(publisher, "_request", lambda method, path, **kw: bodies.append(kw["data"]) or {"id": "c3"})
    publisher.create_resumable_container("caption", 500)
    assert "trial_params" not in bodies[0]

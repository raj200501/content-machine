"""Optional reel fields Meta refuses are dropped one by one; checks after publishing are best-effort."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
import requests

from app.config import Settings
from app.publishing.addons import normalize_addon
from app.publishing.instagram_meta import (
    MAX_COVER_BYTES,
    ContainerFailed,
    InstagramMetaPublisher,
    MetaAPIError,
    PinnedFieldRefused,
)

TOKEN = "tok-SECRET-123"
POLL, _ = normalize_addon({"type": "poll", "question": "Would you take this offer?", "options": ["Yes", "No"]})
PROMPT, _ = normalize_addon({"type": "comment_prompt", "prompt": "What would you ask the recruiter?"})
AUDIO = {"audio_id": "a1", "audio_volume": 15, "video_volume": 100}
# What Meta reported on every failed tunnel delivery; a processing failure reads the same
# but for its code.
DELIVERY_ERROR = "Error: Media upload has failed with error code 2207077"
PROCESSING_ERROR = "Error: Media upload has failed with error code 2207085"
OPTIONAL = ("poll_attachment", "is_comment_prompt_used", "audio_configuration", "audio_name", "cover_url",
            "thumb_offset", "is_ai_generated")


class Reply:
    def __init__(self, payload: dict | None, status: int = 200) -> None:
        self._payload = payload
        self.status_code = status
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


def meta_error(code: int, message: str, subcode: int | None = None, user_msg: str = "", transient: bool = False) -> Reply:
    error: dict = {"type": "OAuthException", "code": code, "message": message}
    if subcode:
        error["error_subcode"] = subcode
    if user_msg:
        error["error_user_msg"] = user_msg
    if transient:
        error["is_transient"] = True
    return Reply({"error": error}, 400)


class FakeGraph:
    """Meta's Graph API as far as reel publishing needs it. Records what was sent."""

    def __init__(self, base_url: str, containers=(), publish_reply=None, reads=None, statuses=None,
                 label_reply=None) -> None:
        self.base = base_url + "/"
        self.container_replies = list(containers)
        self.publish_reply = publish_reply or {"id": "m1"}
        self.reads = reads or {}
        self.statuses = statuses or {"c1": "FINISHED"}  # each container's processing status
        self.error_status = DELIVERY_ERROR  # Meta's status text on a container that ends in ERROR
        # The AI label read-back after publishing (kept apart from the feature checks in calls).
        self.label_reply = label_reply if label_reply is not None else Reply({"id": "m1"})
        self.label_reads: list[str] = []
        self.sent: list[dict] = []  # container fields, one dict per POST
        self.calls: list[tuple] = []

    def __call__(self, method, url, timeout, **kwargs):
        path = url[len(self.base):]
        if method == "GET" and (kwargs.get("params") or {}).get("fields") == "is_ai_generated":
            self.label_reads.append(path)
            if isinstance(self.label_reply, Exception):
                raise self.label_reply
            return self.label_reply
        self.calls.append((method, path, timeout, kwargs))
        if method == "POST" and path == "123/media":
            self.sent.append(dict(kwargs["data"]))
            return self.container_replies.pop(0) if self.container_replies else Reply({"id": "c1"})
        if path in self.statuses:
            reply = {"status_code": self.statuses[path], "id": path}
            if reply["status_code"] == "ERROR":
                reply["status"] = self.error_status
            return Reply(reply)
        if path == "123/media_publish":
            return Reply(self.publish_reply)
        if path in self.reads:
            reply = self.reads[path]
            if isinstance(reply, Exception):
                raise reply
            return reply
        raise AssertionError(f"unexpected call {method} {path}")

    def reads_after_publish(self) -> list[str]:
        paths = [path for _method, path, _timeout, _kw in self.calls]
        return paths[paths.index("123/media_publish") + 1:]


def _publisher(tmp_path: Path, monkeypatch, *, url_mode: bool = True, **graph) -> tuple[InstagramMetaPublisher, FakeGraph]:
    settings = Settings(
        dry_run=False, instagram_access_token=TOKEN, instagram_ig_user_id="123",
        output_dir=tmp_path / "output", assets_dir=tmp_path / "assets", database_path=tmp_path / "db.sqlite",
        media_staging_dir=tmp_path / "output/published/staged",
        public_media_base_url="https://media.example.com" if url_mode else "",
        instagram_upload_mode="url" if url_mode else "resumable",
        turso_database_url="", turso_auth_token="",
    )
    settings.ensure_directories()
    publisher = InstagramMetaPublisher(settings)
    fake = FakeGraph(publisher.base_url, **graph)
    monkeypatch.setattr(publisher.session, "request", fake)
    monkeypatch.setattr(publisher.session, "post", lambda *a, **k: Reply({"success": True}))
    return publisher, fake


def _files(tmp_path: Path) -> tuple[Path, Path]:
    video = tmp_path / "reel.mp4"
    video.write_bytes(b"video" * 20)
    cover = tmp_path / "cover.jpg"
    cover.write_bytes(b"\xff\xd8jpeg\xff\xd9")
    return video, cover


def _optional(fields: dict) -> set[str]:
    return {key for key in OPTIONAL if key in fields}


def test_meta_errors_keep_code_and_subcode_without_the_token(tmp_path: Path, monkeypatch) -> None:
    publisher, _fake = _publisher(tmp_path, monkeypatch)
    refusal = meta_error(100, "Invalid parameter", subcode=2207103, user_msg="The poll options are too long.")
    monkeypatch.setattr(publisher.session, "request", lambda *a, **k: refusal)

    with pytest.raises(MetaAPIError) as caught:
        publisher._request("POST", "123/media", data={"access_token": TOKEN})

    assert caught.value.code == 100 and caught.value.subcode == 2207103
    assert "(subcode 2207103)" in str(caught.value) and "poll options are too long" in str(caught.value)
    assert TOKEN not in str(caught.value)


def test_a_refused_poll_is_dropped_alone_and_the_caption_goes_back(tmp_path: Path, monkeypatch) -> None:
    publisher, fake = _publisher(
        tmp_path, monkeypatch,
        containers=[meta_error(100, "Invalid parameter", subcode=2207103)],
        reads={"m1": Reply({"media_audio_type": "MUSIC", "id": "m1"})},
    )
    video, cover = _files(tmp_path)

    result = publisher.publish_reel(video, "Original caption #tag", "1-hook", thumb_offset_ms=300,
                                    addon=POLL, audio=AUDIO, cover_path=cover)

    first, second = fake.sent
    assert _optional(first) == {"poll_attachment", "audio_configuration", "cover_url", "thumb_offset", "is_ai_generated"}
    assert json.loads(first["poll_attachment"]) == {"option_a": "Yes", "option_b": "No"}
    assert first["caption"] == "Would you take this offer?\n\nOriginal caption #tag"
    assert first["cover_url"] == "https://media.example.com/reels/1-hook-cover.jpg"
    assert json.loads(first["audio_configuration"]) == AUDIO
    assert _optional(second) == {"audio_configuration", "cover_url", "thumb_offset", "is_ai_generated"}
    assert second["caption"] == "Original caption #tag"
    assert result["features"] == {"addon": None, "audio_id": "a1", "cover": True, "audio_name": False,
                                  "dropped": ["addon"], "refused": ["addon"], "suspected": [], "audio_verified": True}
    assert fake.reads_after_publish() == ["m1"]


@pytest.mark.parametrize(
    ("code", "subcode", "message"),
    [
        (190, None, "Error validating access token: Session has expired"),
        (4, None, "Application request limit reached"),
        (9, 2207042, "You reached the maximum number of posts allowed in 24 hours"),
        (100, 2207050, "The Instagram account is restricted"),
        # Meta's business-use-case rate limits (Instagram, Page token): "stop making API calls".
        (80002, None, "There have been too many calls to this Instagram account. Wait a bit and try again."),
        (80001, None, "There have been too many calls to this Page account. Wait a bit and try again."),
    ],
)
def test_token_limit_and_account_errors_are_never_retried(tmp_path: Path, monkeypatch, code, subcode, message) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[meta_error(code, message, subcode=subcode)])
    video, _cover = _files(tmp_path)

    with pytest.raises(MetaAPIError):
        publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=POLL, audio_name="careerstacked")

    assert len(fake.sent) == 1


def test_unnamed_errors_drop_the_new_features_then_everything_but_the_ai_label_and_stop_after_two_retries(
    tmp_path: Path, monkeypatch
) -> None:
    unnamed = meta_error(100, "Invalid parameter")
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[unnamed, unnamed, unnamed])
    video, cover = _files(tmp_path)

    with pytest.raises(PinnedFieldRefused) as caught:
        publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=PROMPT,
                               cover_path=cover, audio_name="careerstacked")

    assert len(fake.sent) == 3
    assert _optional(fake.sent[0]) == {"is_comment_prompt_used", "audio_name", "cover_url", "thumb_offset", "is_ai_generated"}
    assert _optional(fake.sent[1]) == {"thumb_offset", "is_ai_generated"}  # the cover frame and AI label stay
    assert _optional(fake.sent[2]) == {"is_ai_generated"}  # the last resort keeps the pinned AI label
    assert fake.sent[2]["is_ai_generated"] == "true"
    # Refused even then: nothing is published without the label.
    assert "123/media_publish" not in [path for _m, path, _t, _k in fake.calls]
    assert caught.value.pinned == ("ai_label",) and "is_ai_generated" in str(caught.value)
    assert TOKEN not in str(caught.value)


@pytest.mark.parametrize("url_mode", [True, False])
def test_an_unnamed_refusal_leaves_out_the_new_features_together_and_suspects_each(
    tmp_path: Path, monkeypatch, url_mode: bool
) -> None:
    # Meta refuses any container with a poll, with an error that names no field.
    publisher, fake = _publisher(tmp_path, monkeypatch, url_mode=url_mode,
                                 containers=[meta_error(10, "Application does not have permission for this action")])
    video, cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=POLL,
                                    cover_path=cover, audio_name="careerstacked")

    new = ["audio_name", "cover", "addon"] if url_mode else ["audio_name", "addon"]  # no cover without a URL
    assert len(fake.sent) == 2
    assert _optional(fake.sent[1]) == {"thumb_offset", "is_ai_generated"}
    assert fake.sent[1]["caption"] == "caption"
    assert result["features"] == {"addon": None, "audio_id": None, "cover": False, "audio_name": False,
                                  "dropped": new, "refused": [], "suspected": new}
    assert fake.reads_after_publish() == []  # nothing new attached, nothing to read back


def test_the_only_new_feature_left_out_on_an_unnamed_refusal_is_refused(tmp_path: Path, monkeypatch) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[meta_error(10, "Application does not have permission")])
    video, _cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=POLL)

    assert _optional(fake.sent[1]) == {"thumb_offset", "is_ai_generated"}
    assert result["features"]["dropped"] == ["addon"] and result["features"]["refused"] == ["addon"]
    assert result["features"]["suspected"] == []


def test_a_last_resort_drop_blames_no_single_field(tmp_path: Path, monkeypatch) -> None:
    unnamed = meta_error(100, "Invalid parameter")
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[unnamed, unnamed])
    video, cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=POLL,
                                    cover_path=cover, audio_name="careerstacked")

    assert len(fake.sent) == 3 and _optional(fake.sent[2]) == {"is_ai_generated"}  # the pinned label stays
    # Leaving out the new features did not help: the same error came back without them.
    assert result["features"] == {"addon": None, "audio_id": None, "cover": False, "audio_name": False,
                                  "dropped": ["audio_name", "cover", "addon", "thumb_offset"],
                                  "refused": [], "suspected": []}
    assert result["ai_label_sent"] is True


def test_an_unnamed_refusal_of_the_track_counts_when_the_retry_without_it_goes_through(tmp_path: Path, monkeypatch) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[meta_error(100, "Invalid parameter")])
    video, _cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, audio=AUDIO)

    assert _optional(fake.sent[0]) == {"audio_configuration", "thumb_offset", "is_ai_generated"}
    assert _optional(fake.sent[1]) == {"thumb_offset", "is_ai_generated"}  # the cover frame and AI label stay
    assert result["features"]["dropped"] == ["audio"] and result["features"]["refused"] == ["audio"]


@pytest.mark.parametrize(
    "error",
    [
        meta_error(-1, "An unexpected error has occurred. Please retry your request later.", subcode=2207001),
        meta_error(-1, "Create media fail, please try to re-create media", subcode=2207032),
        meta_error(-2, "It takes too long to download the media.", subcode=2207003),
        meta_error(2, "Service temporarily unavailable"),
        meta_error(1, "An unknown error occurred", subcode=99),
        meta_error(100, "Invalid parameter", transient=True),
    ],
)
def test_temporary_errors_are_retried_unchanged_and_blame_nothing(tmp_path: Path, monkeypatch, error) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[error],
                                 reads={"m1": Reply({"media_audio_type": "MUSIC"}),
                                        "m1/poll_attachment": Reply({"poll_attachment": {"option_a": "Yes"}})})
    pauses = []
    monkeypatch.setattr("app.publishing.instagram_meta.time.sleep", pauses.append)
    video, cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=POLL, audio=AUDIO,
                                    cover_path=cover)

    first, second = fake.sent
    assert _optional(first) == _optional(second) == {"poll_attachment", "audio_configuration", "cover_url",
                                                     "thumb_offset", "is_ai_generated"}
    assert pauses == [3]  # a short pause, once
    assert result["features"]["audio_id"] == "a1" and result["features"]["addon"] == "poll"
    assert result["features"]["dropped"] == [] and result["features"]["refused"] == []


def test_a_temporary_error_that_repeats_is_sent_again_unchanged_after_longer_pauses(tmp_path: Path, monkeypatch) -> None:
    again = meta_error(-1, "Create media fail, please try to re-create media", subcode=2207032)
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[again, again],
                                 reads={"m1": Reply({"media_audio_type": "MUSIC"}),
                                        "m1/poll_attachment": Reply({"poll_attachment": {"option_a": "Yes"}})})
    pauses = []
    monkeypatch.setattr("app.publishing.instagram_meta.time.sleep", pauses.append)
    video, cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=POLL, audio=AUDIO,
                                    cover_path=cover)

    everything = {"poll_attachment", "audio_configuration", "cover_url", "thumb_offset", "is_ai_generated"}
    assert [_optional(sent) for sent in fake.sent] == [everything] * 3  # no field can cause it: none dropped
    assert pauses == [3, 6]
    assert result["features"]["audio_id"] == "a1" and result["features"]["addon"] == "poll" and result["features"]["cover"]
    assert result["features"]["dropped"] == result["features"]["refused"] == result["features"]["suspected"] == []


def test_a_temporary_error_that_lasts_fails_the_publish_with_every_feature_kept(tmp_path: Path, monkeypatch) -> None:
    again = meta_error(-1, "Create media fail, please try to re-create media", subcode=2207032)
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[again, again, again])
    monkeypatch.setattr("app.publishing.instagram_meta.time.sleep", lambda _s: None)
    video, _cover = _files(tmp_path)

    with pytest.raises(MetaAPIError):  # the job is retried on the next run, with its features
        publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, audio=AUDIO)

    assert [_optional(sent) for sent in fake.sent] == [{"audio_configuration", "thumb_offset", "is_ai_generated"}] * 3


@pytest.mark.parametrize("length", ["19040", "21040", "190"])
def test_a_number_in_meta_s_message_is_never_taken_for_the_auth_error(tmp_path: Path, monkeypatch, length) -> None:
    # Meta's error table: the 2207057 message ends with the video length, "i.e. {video-length}".
    refusal = meta_error(1, "Invalid parameter", subcode=2207057,
                         user_msg=f"Thumbnail offset must be greater than or equal to 0 and less than video duration, i.e. {length}")
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[refusal])
    video, _cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=99999)

    assert len(fake.sent) == 2 and "thumb_offset" not in fake.sent[1] and "is_ai_generated" in fake.sent[1]
    assert result["features"]["refused"] == ["thumb_offset"]


def test_code_1_with_the_thumbnail_subcode_is_a_refusal_not_a_temporary_error(tmp_path: Path, monkeypatch) -> None:
    error = meta_error(1, "Thumbnail offset must be greater than or equal to 0 and less than video duration",
                       subcode=2207057)
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[error])
    video, _cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=99999)

    assert "thumb_offset" in fake.sent[0] and "thumb_offset" not in fake.sent[1]
    assert result["features"]["refused"] == ["thumb_offset"]


def test_a_named_field_is_not_blamed_when_the_same_error_comes_back_without_it(tmp_path: Path, monkeypatch) -> None:
    # The wording mentions audio, but it is about the video file's own sound, not the track.
    misleading = meta_error(100, "Invalid parameter", user_msg="The audio of this video could not be processed.")
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[misleading, misleading])
    video, _cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, audio=AUDIO)

    assert len(fake.sent) == 3 and "audio_configuration" not in fake.sent[1]
    assert _optional(fake.sent[2]) == {"is_ai_generated"}  # the pinned label is never dropped
    assert result["features"]["dropped"] == ["audio", "thumb_offset"] and result["features"]["refused"] == []
    assert result["ai_label_sent"] is True


@pytest.mark.parametrize(
    ("error", "gone"),
    [
        (meta_error(100, "Invalid parameter", subcode=2207057), "thumb_offset"),
        (meta_error(100, "Invalid parameter", subcode=2207004), "cover_url"),
        (meta_error(100, "Invalid parameter: audio_configuration"), "audio_configuration"),
        (meta_error(100, "Invalid parameter", user_msg="The poll could not be created."), "poll_attachment"),
        (meta_error(100, "Media download has failed: https://media.example.com/reels/1-hook-cover.jpg",
                    subcode=2207052), "cover_url"),
    ],
)
def test_an_error_that_names_a_field_drops_only_that_field(tmp_path: Path, monkeypatch, error, gone) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[error],
                                 reads={"m1": Reply({"media_audio_type": "MUSIC"}),
                                        "m1/poll_attachment": Reply({"poll_attachment": {"option_a": "Yes"}})})
    video, cover = _files(tmp_path)

    publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=POLL, audio=AUDIO, cover_path=cover)

    assert len(fake.sent) == 2
    assert _optional(fake.sent[0]) - _optional(fake.sent[1]) == {gone}


def test_audio_name_is_sent_only_without_an_instagram_track_and_dropped_alone(tmp_path: Path, monkeypatch) -> None:
    refusal = meta_error(100, "Invalid parameter", user_msg="audio_name can only be set once")
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[refusal])
    video, _cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, audio_name="careerstacked • CS career tips")

    assert fake.sent[0]["audio_name"] == "careerstacked • CS career tips"
    assert _optional(fake.sent[1]) == {"thumb_offset", "is_ai_generated"}
    assert result["features"]["dropped"] == ["audio_name"]


def test_the_resumable_path_drops_only_the_refused_field(tmp_path: Path, monkeypatch) -> None:
    refusal = meta_error(100, "Invalid parameter", user_msg="The audio could not be attached to this reel.")
    publisher, fake = _publisher(
        tmp_path, monkeypatch, url_mode=False,
        containers=[refusal, Reply({"id": "c1", "uri": "https://rupload.facebook.com/ig-api-upload/v24.0/c1"})],
        reads={"m1/prompt_response": Reply({"data": []})},
    )
    uploads = []
    monkeypatch.setattr(publisher.session, "post", lambda url, **k: uploads.append(url) or Reply({"success": True}))
    video, cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=PROMPT, audio=AUDIO,
                                    cover_path=cover)

    first, second = fake.sent
    assert first["upload_type"] == second["upload_type"] == "resumable"
    assert _optional(first) == {"is_comment_prompt_used", "audio_configuration", "thumb_offset", "is_ai_generated"}
    assert _optional(second) == {"is_comment_prompt_used", "thumb_offset", "is_ai_generated"}  # no cover without a URL
    assert second["caption"] == "What would you ask the recruiter?\n\ncaption"
    assert uploads == ["https://rupload.facebook.com/ig-api-upload/v24.0/c1"]
    assert result["upload"] == "resumable"
    assert result["features"] == {"addon": "comment_prompt", "audio_id": None, "cover": False, "audio_name": False,
                                  "dropped": ["audio"], "refused": ["audio"], "suspected": [], "addon_verified": True}


def _waits(publisher: InstagramMetaPublisher, monkeypatch) -> list[int]:
    """How long publish_reel lets each container take (the real poll runs; no status here needs a pause)."""

    waits: list[int] = []
    poll = publisher.poll_until_ready
    monkeypatch.setattr(publisher, "poll_until_ready",
                        lambda creation_id, timeout_seconds=600: waits.append(timeout_seconds) or poll(creation_id, timeout_seconds))
    return waits


def test_a_url_container_meta_cannot_finish_goes_out_as_a_direct_upload(tmp_path: Path, monkeypatch) -> None:
    # Meta's "Media upload has failed" (2207077) came from tunnels it could not reach: the
    # file itself goes next, with every extra still on it, and nothing is blamed.
    uri = "https://rupload.facebook.com/ig-api-upload/v24.0/"
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[Reply({"id": "c1"}), Reply({"id": "c2", "uri": uri + "c2"})],
                                 statuses={"c1": "ERROR", "c2": "FINISHED"})
    uploads = []
    monkeypatch.setattr(publisher.session, "post", lambda url, **k: uploads.append(url) or Reply({"success": True}))
    waits = _waits(publisher, monkeypatch)
    video, cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, audio=AUDIO, cover_path=cover)

    first, second = fake.sent
    assert "video_url" in first and _optional(first) == {"audio_configuration", "cover_url", "thumb_offset", "is_ai_generated"}
    assert second["upload_type"] == "resumable" and "video_url" not in second and second["caption"] == "caption"
    assert _optional(second) == {"audio_configuration", "thumb_offset", "is_ai_generated"}  # the cover needs the URL
    assert uploads == [uri + "c2"]
    assert result["upload"] == "resumable" and result["media_url"] == "" and result["creation_id"] == "c2"
    features = result["features"]
    assert features["audio_id"] == AUDIO["audio_id"] and features["cover"] is False  # the track stays on
    assert (features["dropped"], features["refused"], features["suspected"]) == (["cover"], [], [])
    assert waits == [600, 300]  # the second wait is shorter, to stay inside the run's time limit


def test_a_url_container_meta_could_not_process_leaves_the_cover_suspected(tmp_path: Path, monkeypatch) -> None:
    # 2207085 (a processing failure on a tunnel that answered) also reads "Media upload has failed":
    # the direct upload still goes, but the cover it left off is suspected, so a cover Meta keeps
    # failing on is still paused after its misses.
    uri = "https://rupload.facebook.com/ig-api-upload/v24.0/"
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[Reply({"id": "c1"}), Reply({"id": "c2", "uri": uri + "c2"})],
                                 statuses={"c1": "ERROR", "c2": "FINISHED"})
    fake.error_status = PROCESSING_ERROR
    monkeypatch.setattr(publisher.session, "post", lambda url, **k: Reply({"success": True}))
    _waits(publisher, monkeypatch)
    video, cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, audio=AUDIO, cover_path=cover)

    assert result["upload"] == "resumable" and result["features"]["audio_id"] == AUDIO["audio_id"]
    features = result["features"]
    assert (features["dropped"], features["refused"], features["suspected"]) == (["cover"], [], ["cover"])


@pytest.mark.parametrize("status", ["Error: Media upload has failed with error code 2207077",
                                    "Error: The media could not be fetched from this uri (2207052)",
                                    "Error: Video download failed with: HTTP error code 503"])
def test_a_failed_delivery_blames_nothing(status: str, tmp_path: Path, monkeypatch) -> None:
    uri = "https://rupload.facebook.com/ig-api-upload/v24.0/"
    publisher, fake = _publisher(tmp_path, monkeypatch, containers=[Reply({"id": "c1"}), Reply({"id": "c2", "uri": uri + "c2"})],
                                 statuses={"c1": "ERROR", "c2": "FINISHED"})
    fake.error_status = status
    monkeypatch.setattr(publisher.session, "post", lambda url, **k: Reply({"success": True}))
    _waits(publisher, monkeypatch)
    video, cover = _files(tmp_path)

    features = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, cover_path=cover)["features"]

    assert (features["dropped"], features["refused"], features["suspected"]) == (["cover"], [], [])


def test_a_track_meta_cannot_process_fails_both_deliveries_then_goes_without_it(tmp_path: Path, monkeypatch) -> None:
    uri = "https://rupload.facebook.com/ig-api-upload/v24.0/"
    publisher, fake = _publisher(tmp_path, monkeypatch,
                                 containers=[Reply({"id": "c1"}), Reply({"id": "c2", "uri": uri + "c2"}),
                                             Reply({"id": "c3", "uri": uri + "c3"})],
                                 statuses={"c1": "ERROR", "c2": "ERROR", "c3": "FINISHED"})
    uploads = []
    monkeypatch.setattr(publisher.session, "post", lambda url, **k: uploads.append(url) or Reply({"success": True}))
    waits = _waits(publisher, monkeypatch)
    video, _cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, audio=AUDIO)

    first, second, third = fake.sent
    assert "video_url" in first and second["upload_type"] == third["upload_type"] == "resumable"
    assert "audio_configuration" in second
    assert _optional(third) == {"thumb_offset", "is_ai_generated"}  # voice and effects only, still labelled
    assert uploads == [uri + "c2", uri + "c3"]
    assert result["creation_id"] == "c3" and result["instagram_media_id"] == "m1"
    assert result["features"] == {"addon": None, "audio_id": None, "cover": False, "audio_name": False,
                                  "dropped": ["audio"], "refused": ["audio"], "suspected": []}
    assert waits == [600, 300, 300]
    assert fake.reads_after_publish() == []


def test_a_direct_upload_sends_the_file_again_for_the_second_container(tmp_path: Path, monkeypatch) -> None:
    uri = "https://rupload.facebook.com/ig-api-upload/v24.0/"
    publisher, fake = _publisher(tmp_path, monkeypatch, url_mode=False,
                                 containers=[Reply({"id": "c1", "uri": uri + "c1"}), Reply({"id": "c2", "uri": uri + "c2"})],
                                 statuses={"c1": "ERROR", "c2": "FINISHED"})
    uploads = []
    monkeypatch.setattr(publisher.session, "post", lambda url, **k: uploads.append(url) or Reply({"success": True}))
    video, _cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=PROMPT, audio=AUDIO)

    assert uploads == [uri + "c1", uri + "c2"]
    assert fake.sent[1]["upload_type"] == "resumable" and fake.sent[1]["caption"] == "caption"
    assert _optional(fake.sent[1]) == {"thumb_offset", "is_ai_generated"}
    assert result["upload"] == "resumable" and result["creation_id"] == "c2"
    assert result["features"]["dropped"] == ["audio", "addon"] and result["features"]["refused"] == []
    assert result["features"]["suspected"] == ["audio", "addon"]  # either one could have failed it


@pytest.mark.parametrize(("extras", "containers"), [({"audio": AUDIO}, 3), ({}, 2)])
def test_a_reel_meta_cannot_finish_either_way_fails_the_publish(tmp_path: Path, monkeypatch, extras, containers) -> None:
    uri = "https://rupload.facebook.com/ig-api-upload/v24.0/"
    publisher, fake = _publisher(tmp_path, monkeypatch,
                                 containers=[Reply({"id": "c1"}), Reply({"id": "c2", "uri": uri + "c2"}),
                                             Reply({"id": "c3", "uri": uri + "c3"})],
                                 statuses={"c1": "ERROR", "c2": "ERROR", "c3": "ERROR"})
    video, _cover = _files(tmp_path)

    with pytest.raises(ContainerFailed, match="Meta container failed"):
        publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, **extras)

    # The URL, then the file itself; then, only with something new on it, the file without it.
    assert len(fake.sent) == containers and fake.sent[1]["upload_type"] == "resumable"
    assert not any(path == "123/media_publish" for _method, path, _timeout, _kw in fake.calls)


def test_a_direct_upload_meta_cannot_finish_never_goes_back_to_the_url(tmp_path: Path, monkeypatch) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch, url_mode=False, containers=[Reply({"id": "c1"})],
                                 statuses={"c1": "ERROR"})
    video, _cover = _files(tmp_path)

    with pytest.raises(ContainerFailed):
        publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300)

    assert len(fake.sent) == 1 and fake.sent[0]["upload_type"] == "resumable"


@pytest.mark.parametrize(("name", "size"), [("cover.png", 10), ("cover.jpg", 0), ("gone.jpg", None),
                                           ("big.jpg", MAX_COVER_BYTES + 1)])
def test_unusable_covers_keep_the_thumb_offset_frame(tmp_path: Path, monkeypatch, name, size) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch)
    video, _cover = _files(tmp_path)
    cover = tmp_path / name
    if size is not None:
        cover.write_bytes(b"x" * size)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, cover_path=cover)

    assert "cover_url" not in fake.sent[0] and fake.sent[0]["thumb_offset"] == "300"
    assert result["features"]["cover"] is False


def test_the_staged_cover_is_cleaned_up_after_publishing(tmp_path: Path, monkeypatch) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch)
    video, cover = _files(tmp_path)

    publisher.publish_reel(video, "caption", "1-hook", cover_path=cover)

    assert fake.sent[0]["cover_url"].endswith("/reels/1-hook-cover.jpg")
    assert not (publisher.settings.media_staging_dir / "reels" / "1-hook-cover.jpg").exists()
    assert cover.exists()  # the render's own file stays


def test_meta_reporting_a_failed_add_on_counts_as_not_attached(tmp_path: Path, monkeypatch) -> None:
    publisher, fake = _publisher(
        tmp_path, monkeypatch,
        publish_reply={"id": "m1", "caption_add_on_attachment_status": "POLL_CREATION_FAILURE"},
        reads={"m1": Reply({"media_audio_type": "ORIGINAL_SOUND"})},
    )
    video, _cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", addon=POLL, audio=AUDIO)

    assert result["caption_add_on_attachment_status"] == "POLL_CREATION_FAILURE"
    assert result["features"]["addon"] == "poll"
    assert result["features"]["addon_verified"] is False and result["features"]["audio_verified"] is False
    assert fake.reads_after_publish() == ["m1"]  # Meta already said so; no poll read


@pytest.mark.parametrize(
    ("addon", "reads", "expected"),
    [
        (POLL, {"m1/poll_attachment": Reply({"poll_attachment": {"option_a": "Yes", "total_votes": 0}})}, True),
        (POLL, {"m1/poll_attachment": Reply({"poll_attachment": None})}, False),
        (POLL, {"m1/poll_attachment": Reply({"error": {"code": 1}}, 500)}, None),
        (POLL, {"m1/poll_attachment": requests.Timeout("slow")}, None),
        (PROMPT, {"m1/prompt_response": Reply({"data": []})}, True),
        (PROMPT, {"m1/prompt_response": Reply({"data": None})}, False),
        (PROMPT, {"m1/prompt_response": Reply({"error": {"code": 10}}, 400)}, None),
    ],
)
def test_add_on_read_back(tmp_path: Path, monkeypatch, addon, reads, expected) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch, reads=reads)

    checks = publisher.verify_features("m1", {"addon": addon["type"], "audio_id": None}, {"id": "m1"})

    assert checks == {"addon_verified": expected}
    (method, path, timeout, kwargs), = fake.calls
    assert method == "GET" and timeout <= 4
    if addon is PROMPT:
        assert kwargs["params"]["fields"] == "id"  # never commenters' names or text


@pytest.mark.parametrize(("audio_type", "expected"), [("MUSIC", True), ("ORIGINAL_SOUND", False), (None, None)])
def test_music_read_back(tmp_path: Path, monkeypatch, audio_type, expected) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch, reads={"m1": Reply({"media_audio_type": audio_type, "id": "m1"})})

    checks = publisher.verify_features("m1", {"addon": None, "audio_id": "a1"}, {"id": "m1"})

    assert checks == {"audio_verified": expected}
    assert fake.calls[0][3]["params"]["fields"] == "media_audio_type"


def test_failed_checks_never_fail_the_post_and_never_log_the_token(tmp_path: Path, monkeypatch, caplog) -> None:
    leaky = requests.ConnectionError(f"https://graph.facebook.com/v24.0/m1?access_token={TOKEN}")
    publisher, fake = _publisher(
        tmp_path, monkeypatch,
        containers=[meta_error(100, "Invalid parameter", subcode=2207103)],
        reads={"m1": leaky},
    )
    video, _cover = _files(tmp_path)
    caplog.set_level(logging.DEBUG)

    result = publisher.publish_reel(video, "caption", "1-hook", addon=POLL, audio=AUDIO)

    assert result["instagram_media_id"] == "m1"
    assert result["features"]["audio_verified"] is None
    assert TOKEN not in caplog.text and "Would you take this offer" not in caplog.text
    assert "subcode 2207103" in caplog.text


def test_trending_music_reads_the_list_once_with_a_short_timeout(tmp_path: Path, monkeypatch) -> None:
    tracks = [{"audio_id": "1", "title": "Run", "display_artist": "X", "duration_in_ms": 90000}, "junk"]
    publisher, fake = _publisher(tmp_path, monkeypatch, reads={"ig_audio": Reply({"audio": tracks})})

    assert publisher.trending_music() == tracks[:1]
    (method, path, timeout, kwargs), = fake.calls
    assert (method, path, timeout) == ("GET", "ig_audio", 10)
    assert kwargs["params"] == {"audio_type": "music", "user_id": "123", "access_token": TOKEN}

    fake.reads["ig_audio"] = Reply({"error": {"code": 10, "message": "no permission"}}, 400)
    assert publisher.trending_music() is None
    fake.reads["ig_audio"] = requests.ConnectionError("down")
    assert publisher.trending_music() is None


def test_dry_run_makes_no_network_calls(tmp_path: Path, monkeypatch) -> None:
    publisher, fake = _publisher(tmp_path, monkeypatch)
    publisher.settings.dry_run = True
    video, cover = _files(tmp_path)

    result = publisher.publish_reel(video, "caption", "1-hook", thumb_offset_ms=300, addon=POLL, audio=AUDIO, cover_path=cover)

    assert fake.calls == []
    assert result["mode"] == "dry_run"
    assert result["features"] == {"addon": "poll", "audio_id": "a1", "cover": True, "audio_name": False,
                                  "dropped": [], "refused": [], "suspected": []}

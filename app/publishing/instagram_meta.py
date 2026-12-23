"""Official Meta / Instagram publishing adapter."""

from __future__ import annotations

import json
import logging
import re
import shutil
import time
from pathlib import Path
from urllib.parse import quote

import requests

from app.config import Settings
from app.deadline import Deadline
from app.publishing.addons import addon_params, caption_for_addon
from app.retry_utils import retry, retry_if_exception_type, stop_after_attempt, wait_exponential
from app.utils import ensure_directory, slugify


def _load_boto3():
    try:  # pragma: no cover - optional dependency in some test envs.
        import boto3
    except Exception:  # pragma: no cover
        return None
    return boto3


LOG = logging.getLogger(__name__)

# Optional reel container features. When Meta refuses one, the container is retried
# without just that feature (at most twice); thumb_offset, the AI label and the
# cover are kept whenever possible. A pinned feature is never left out: the AI label
# of a reel with a synthetic voice. When Meta refuses a container that carries nothing
# but the required fields and the pinned ones, the reel is not published at all
# (PinnedFieldRefused) rather than published without them.
MAX_FEATURE_RETRIES = 2
# The features this package adds; thumb_offset, the AI label and trial params went out
# for months before them. When Meta's refusal names no field, the first retry leaves
# out all of these together and keeps the older ones; only a retry after that leaves
# out every optional field that is not pinned. Errors Meta calls temporary drop nothing
# (TRANSIENT_* below).
NEW_FEATURES = ("audio_name", "audio", "cover", "addon")
# The container field each pinnable feature carries (for messages).
PINNED_FIELDS = {"ai_label": "is_ai_generated"}
ADDON_SUBCODES = range(2207101, 2207108)  # Caption add-ons guide, "Error codes"
FEATURE_SUBCODES = {2207057: "thumb_offset", 2207004: "cover", 2207005: "cover", 2207009: "cover"}
FEATURE_WORDS = (
    (re.compile(r"audio_name"), "audio_name"),
    (re.compile(r"audio_configuration|audio_id|audio_volume|video_volume|\baudio"), "audio"),
    (re.compile(r"\bpoll|comment_prompt|\bprompt\b|add-on|add_on"), "addon"),
    (re.compile(r"\bcover"), "cover"),
    (re.compile(r"\bthumb"), "thumb_offset"),
    (re.compile(r"\btrial"), "trial"),
    (re.compile(r"ai_generated"), "ai_label"),
)
# Auth, throttling, the daily limit, a restricted account or a spam block: dropping a
# field cannot help, so these are never retried. 80002 (Instagram) and 80001 (Page
# token) are Meta's rate limits, where Meta says to stop calling (Graph API "Rate Limits").
NO_RETRY_CODES = {4, 17, 32, 102, 190, 613, 80001, 80002}
NO_RETRY_SUBCODES = {2207042, 2207050, 2207051}
# Errors Meta documents as temporary ("try again"): Graph API codes 1 and 2 (unless the
# subcode names a field: code 1 also carries the thumbnail-offset refusal), Instagram's
# publishing subcodes below, and any error marked "is_transient". No field causes them,
# so the container is sent again unchanged, after a pause that grows each time; nothing
# is dropped or blamed for them. If they last, the publish fails and the next run tries
# again with every feature.
TRANSIENT_CODES = {1, 2}
TRANSIENT_SUBCODES = {2207001, 2207003, 2207008, 2207020, 2207032, 2207053}
TRANSIENT_PAUSE_SECONDS = 3
# Every container after one Meta took but could not finish (status ERROR): the reel's file as a
# direct upload, then one without the new features. Their wait is shorter, to stay well inside
# the run's time limit.
RETRY_READY_SECONDS = 300
# A container failure that means Meta could not get the file from its URL, not that it could not
# take the reel. 2207077 is undocumented: every one here came from a quick tunnel that never
# answered. 2207052 "could not be fetched", 2207076 "media download has failed", 2207003 "took too
# long to download". A processing failure (2207085, 2207082) also reads "Media upload has failed",
# so the code decides, not the wording.
DELIVERY_FAILURE = re.compile(r"\b(?:2207077|2207052|2207076|2207003)\b|download (?:has )?failed|could not be fetched", re.I)
# A reel file Meta can take as a direct (resumable) upload when it cannot fetch it from its URL,
# and the features that only work on the URL path (a cover is fetched from the same host).
DIRECT_SUFFIXES = {".mp4", ".mov"}
URL_ONLY_FEATURES = ("cover", "trial")
CHECK_TIMEOUT_SECONDS = 4  # each post-publish check; they never hold a post up for long
# Container polling stops this long before the run's time limit (app/deadline.py), leaving
# room to publish what is ready and to save the run's state before the job is killed.
POLL_DEADLINE_MARGIN_SECONDS = 30
AUDIO_LIST_TIMEOUT_SECONDS = 10
RECENT_MEDIA_TIMEOUT_SECONDS = 10  # the duplicate check before a post (publish_queue)
MAX_COVER_BYTES = 8 * 1024 * 1024


class MetaAPIError(RuntimeError):
    """A non-retryable 4xx response from the Graph API."""

    def __init__(
        self, message: str, code: int | None = None, subcode: int | None = None, transient: bool = False
    ) -> None:
        super().__init__(message)
        self.code = code
        self.subcode = subcode
        self.transient = transient


class ContainerFailed(RuntimeError):
    """Meta took the container but could not finish it (status ERROR or EXPIRED)."""


class PinnedFieldRefused(MetaAPIError):
    """Meta refused a container that carried only its required fields and the pinned ones
    (the AI label). Nothing was published: a reel never goes out without a pinned field."""

    def __init__(self, message: str, code: int | None = None, subcode: int | None = None, pinned=()) -> None:
        super().__init__(message, code=code, subcode=subcode)
        self.pinned = tuple(pinned)


def _never_retry(exc: MetaAPIError) -> bool:
    # Meta's parsed code only: the message also carries Meta's text for the user, where a
    # number such as a video length ("i.e. 19040") must not read as error 190.
    return exc.code in NO_RETRY_CODES or exc.subcode in NO_RETRY_SUBCODES


def _subcode_feature(exc: MetaAPIError) -> str | None:
    return "addon" if exc.subcode in ADDON_SUBCODES else FEATURE_SUBCODES.get(exc.subcode or 0)


def _is_transient(exc: MetaAPIError) -> bool:
    if exc.transient or exc.subcode in TRANSIENT_SUBCODES:
        return True
    return exc.code in TRANSIENT_CODES and _subcode_feature(exc) is None


def _named_feature(exc: MetaAPIError, features: dict[str, dict[str, str]]) -> str | None:
    """The optional feature Meta's error names, by subcode or wording; None when it names none."""

    by_code = _subcode_feature(exc)
    if by_code in features:
        return by_code
    text = str(exc).lower()
    cover_url = (features.get("cover") or {}).get("cover_url", "")
    if exc.subcode == 2207052 and cover_url and cover_url.rsplit("/", 1)[-1].lower() in text:
        return "cover"  # "media could not be fetched" names the URL it could not fetch
    for pattern, name in FEATURE_WORDS:
        if name in features and pattern.search(text):
            return name
    return None


def _safe_request_error(exc: requests.RequestException, path: str) -> requests.RequestException:
    """The same kind of error without the URL: Graph API URLs carry the access token
    in their query string, and error text ends up in public logs and issues."""

    message = f"{type(exc).__name__} calling Meta {path.split('?')[0]}"
    try:
        return type(exc)(message)
    except Exception:
        return requests.RequestException(message)


class InstagramMetaPublisher:
    """Publish reels through the official Content Publishing API."""

    def __init__(self, settings: Settings, deadline: Deadline | None = None) -> None:
        self.settings = settings
        # The run's time limit (app/deadline.py): container polling stops before it.
        self.deadline = deadline
        self.session = requests.Session()
        self._publish_credentials: tuple[str, str] | None = None
        self._followers: int | None = None

    def publish_credentials(self) -> tuple[str, str]:
        """Return (access_token, ig_user_id) to publish with.

        If INSTAGRAM_IG_USER_ID is set, INSTAGRAM_ACCESS_TOKEN is used as-is (a Page
        token). Otherwise INSTAGRAM_ACCESS_TOKEN is treated as a (long-lived) user
        token: the Page connected to the Instagram Professional account is looked up
        and its Page token and Instagram user ID are used. That way only a single
        GitHub secret is needed.
        """

        if self._publish_credentials is not None:
            return self._publish_credentials
        token = self.settings.instagram_access_token
        if not token:
            raise RuntimeError("INSTAGRAM_ACCESS_TOKEN is required for live publishing")
        if self.settings.instagram_ig_user_id:
            self._publish_credentials = (token, self.settings.instagram_ig_user_id)
            return self._publish_credentials
        pages = self._request(
            "GET",
            "me/accounts",
            params={
                "fields": "id,name,access_token,instagram_business_account{id,username}",
                "access_token": token,
            },
        )
        for page in pages.get("data", []):
            instagram = page.get("instagram_business_account") or {}
            if instagram.get("id") and page.get("access_token"):
                self._publish_credentials = (str(page["access_token"]), str(instagram["id"]))
                return self._publish_credentials
        raise RuntimeError(
            "No Facebook Page with a connected Instagram Professional account was found for "
            "INSTAGRAM_ACCESS_TOKEN. Link the Instagram account to a Page (Instagram app → "
            "Edit profile → Facebook → Connect) or set INSTAGRAM_IG_USER_ID."
        )

    @property
    def base_url(self) -> str:
        return f"https://graph.facebook.com/{self.settings.meta_graph_api_version}"

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=12),
        retry=retry_if_exception_type(requests.RequestException),
        reraise=True,
    )
    def _request(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = self.session.request(
                method,
                f"{self.base_url}/{path.lstrip('/')}",
                timeout=self.settings.request_timeout_seconds,
                **kwargs,
            )
        except requests.RequestException as exc:
            raise _safe_request_error(exc, path) from None
        if response.status_code >= 400:
            # Surface Meta's error message (never the token) instead of a bare HTTP code.
            code = subcode = None
            transient = False
            try:
                error = response.json().get("error", {})
                detail = f"{error.get('type', '')} {error.get('code', '')}: {error.get('message', '')}".strip()
                code = int(error["code"]) if str(error.get("code", "")).isdigit() else None
                subcode = int(error["error_subcode"]) if str(error.get("error_subcode", "")).isdigit() else None
                transient = error.get("is_transient") is True
                if subcode:
                    detail += f" (subcode {subcode})"
                user_message = str(error.get("error_user_msg") or "").strip()
                if user_message and user_message not in detail:
                    detail += f" {user_message[:200]}"
            except (ValueError, AttributeError):
                detail = response.text[:300]
            if response.status_code < 500:
                raise MetaAPIError(
                    f"Meta API {response.status_code} on {path.split('?')[0]}: {detail}",
                    code=code, subcode=subcode, transient=transient,
                )
            # Retried by the decorator; the message leaves out the URL (it holds the token).
            raise requests.HTTPError(f"Meta API {response.status_code} on {path.split('?')[0]}: {detail}"[:400])
        return response.json()

    def exchange_for_long_lived_token(self, short_lived_token: str | None = None) -> dict[str, str]:
        """Swap a short-lived Graph API Explorer token for long-lived credentials.

        Returns the 60-day user token and, for each connected Page, a Page token.
        Page tokens minted from a long-lived user token do not expire, which makes
        them the right value for unattended GitHub Actions publishing.
        """

        token = short_lived_token or self.settings.instagram_access_token
        if not (token and self.settings.instagram_app_id and self.settings.instagram_app_secret):
            raise RuntimeError("INSTAGRAM_ACCESS_TOKEN, INSTAGRAM_APP_ID and INSTAGRAM_APP_SECRET are required")
        data = self._request(
            "GET",
            "oauth/access_token",
            params={
                "grant_type": "fb_exchange_token",
                "client_id": self.settings.instagram_app_id,
                "client_secret": self.settings.instagram_app_secret,
                "fb_exchange_token": token,
            },
        )
        long_lived = str(data["access_token"])
        pages = self._request(
            "GET",
            "me/accounts",
            params={
                "fields": "id,name,access_token,instagram_business_account{id,username}",
                "access_token": long_lived,
            },
        )
        result = {"user_token": long_lived}
        for page in pages.get("data", []):
            instagram = page.get("instagram_business_account") or {}
            if instagram.get("id") and page.get("access_token"):
                result.setdefault("page_token", str(page["access_token"]))
                result.setdefault("instagram_ig_user_id", str(instagram["id"]))
                result.setdefault("username", str(instagram.get("username", "")))
                result.setdefault("page_name", str(page.get("name", "")))
        return result

    def _object_key(self, staged_name: str) -> str:
        return f"reels/{staged_name}"

    def _r2_client(self):
        boto3_module = _load_boto3()
        if boto3_module is None:
            raise RuntimeError("boto3 is required for R2 uploads. Install project dependencies first.")
        if not self.settings.use_r2_storage:
            raise RuntimeError("R2 storage is not configured")
        return boto3_module.client(
            "s3",
            endpoint_url=self.settings.r2_s3_endpoint,
            aws_access_key_id=self.settings.r2_access_key_id,
            aws_secret_access_key=self.settings.r2_secret_access_key,
            region_name=self.settings.r2_region,
        )

    def _upload_r2_object(self, staged_path: Path, object_key: str) -> None:
        client = self._r2_client()
        extra_args = {"ContentType": "video/mp4" if staged_path.suffix.lower() == ".mp4" else "application/octet-stream"}
        client.upload_file(str(staged_path), self.settings.r2_bucket, object_key, ExtraArgs=extra_args)

    def _delete_r2_object(self, object_key: str) -> None:
        client = self._r2_client()
        client.delete_object(Bucket=self.settings.r2_bucket, Key=object_key)

    def stage_media(self, render_path: Path, slug: str) -> tuple[Path, str, str]:
        staged_name = f"{slugify(slug)}{render_path.suffix}"
        object_key = self._object_key(staged_name)
        staged_path = ensure_directory(self.settings.media_staging_dir) / object_key
        ensure_directory(staged_path.parent)
        shutil.copy2(render_path, staged_path)
        if self.settings.use_r2_storage and not self.settings.dry_run:
            self._upload_r2_object(staged_path, object_key)
        if not self.settings.public_media_base_url:
            if self.settings.dry_run:
                return staged_path, f"https://example.invalid/{quote(object_key)}", object_key
            if self.settings.direct_upload and staged_path.suffix.lower() in DIRECT_SUFFIXES:
                return staged_path, "", object_key  # uploaded straight to Instagram
            raise ValueError("PUBLIC_MEDIA_BASE_URL is required for live Meta publishing")
        media_url = self.settings.public_media_base_url.rstrip("/") + "/" + quote(object_key)
        return staged_path, media_url, object_key

    def cleanup_staged_media(self, staged_path: Path, object_key: str) -> None:
        if self.settings.delete_staged_media_after_publish and self.settings.use_r2_storage:
            self._delete_r2_object(object_key)
        if self.settings.delete_staged_media_after_publish and staged_path.exists():
            staged_path.unlink(missing_ok=True)

    def token_status(self, self_check: bool = False) -> dict:
        """What Meta reports about the access token (validity, expiry, data access, permissions).

        Checked with the app's credentials when both are set, else (or with ``self_check``)
        with the token itself."""

        token = self.settings.instagram_access_token
        if not token:
            return {}
        app_id, app_secret = self.settings.instagram_app_id, self.settings.instagram_app_secret
        checker = f"{app_id}|{app_secret}" if app_id and app_secret and not self_check else token
        info = self._request("GET", "debug_token", params={"input_token": token, "access_token": checker}).get("data") or {}
        return {
            "valid": bool(info.get("is_valid")),
            "type": str(info.get("type", "")),
            "expires_at": int(info.get("expires_at") or 0),
            "data_access_expires_at": int(info.get("data_access_expires_at") or 0),
            "scopes": sorted(str(scope) for scope in info.get("scopes") or []),
        }

    def followers_count(self) -> int | None:
        """Current follower count (used to decide when Trial Reels are available)."""

        if self._followers is not None:
            return self._followers
        try:
            token, ig_user_id = self.publish_credentials()
            data = self._request("GET", ig_user_id, params={"fields": "followers_count", "access_token": token})
            self._followers = int(data.get("followers_count", 0))
        except Exception as exc:
            LOG.warning("Could not read follower count: %s", exc)
            self._followers = None
        return self._followers

    def use_trial_reel(self, category: str | None) -> bool:
        if self.settings.trial_reels != "auto" or not category:
            return False
        if category not in {c.strip() for c in self.settings.trial_reel_categories.split(",") if c.strip()}:
            return False
        followers = self.followers_count()
        return followers is not None and followers >= self.settings.trial_reels_min_followers

    def _base_features(
        self, thumb_offset_ms: int | None, trial: bool, ai_label: bool = False
    ) -> dict[str, dict[str, str]]:
        features: dict[str, dict[str, str]] = {}
        if thumb_offset_ms is not None:
            # Cover frame: the moment the hook is fully on screen.
            features["thumb_offset"] = {"thumb_offset": str(int(thumb_offset_ms))}
        if self.settings.label_ai_generated or ai_label:
            # The voice is synthetic; Meta asks for realistic synthetic audio to be disclosed.
            # ai_label (a synthetic voice) sends it whatever LABEL_AI_GENERATED says.
            features["ai_label"] = {"is_ai_generated": "true"}
        if trial:
            # Shown to non-followers first; shared to followers automatically if it performs.
            features["trial"] = {"trial_params": json.dumps({"graduation_strategy": "SS_PERFORMANCE"})}
        return features

    def _open_container(
        self, payload: dict[str, str], features: dict[str, dict[str, str]], label: str, pinned=()
    ) -> tuple[dict, dict[str, dict[str, str]], dict[str, list[str]]]:
        """POST a reel container with its optional features; none of them ever blocks the post,
        and none of the ``pinned`` ones is ever left out.

        When Meta refuses the container it is sent again, at most MAX_FEATURE_RETRIES times:
        after an error Meta calls temporary, unchanged; after an error that names a
        feature, without just that feature; after any other refusal, first without the
        new features (NEW_FEATURES), then without every optional field that is not
        pinned. A pinned feature stays even when Meta's error names it. When Meta refuses
        a container that carries nothing but the required fields and the pinned ones
        (and the error is not a temporary one), PinnedFieldRefused is raised: nothing is
        published without them. A feature's fields may override the payload (an add-on
        brings its caption).

        Returns (Meta's reply, the features it accepted, the record of those left out:
        "dropped" all of them, "refused" those Meta refused, "suspected" new features
        left out together after a refusal that named none of them). A feature counts as
        refused when Meta's error named it and that error did not come back without it,
        or when it was the only new feature left out and the retry went through; when
        several were, that retry cannot tell which, so each is suspected. The last-resort
        drop blames none.
        """

        token, ig_user_id = self.publish_credentials()
        features = dict(features)
        pinned = frozenset(name for name in pinned if name in features)
        record: dict[str, list[str]] = {"dropped": [], "refused": [], "suspected": []}
        pending: dict | None = None  # the last drop, blamed once the next try bears it out
        pauses = 0
        for retry_number in range(MAX_FEATURE_RETRIES + 1):
            fields = {key: value for group in features.values() for key, value in group.items()}
            try:
                data = self._request("POST", f"{ig_user_id}/media", data={**payload, **fields, "access_token": token})
            except MetaAPIError as exc:
                if pending and pending["named"] and pending["error"] != str(exc):
                    record["refused"] += pending["names"]  # Meta named it, and its error went away without it
                pending = None
                if _never_retry(exc):
                    raise
                droppable = {name: group for name, group in features.items() if name not in pinned}
                if pinned and not droppable and not _is_transient(exc):
                    raise self._pinned_refusal(exc, pinned, label) from exc
                if retry_number == MAX_FEATURE_RETRIES:
                    raise
                if _is_transient(exc):
                    pauses += 1
                    LOG.warning(
                        "%s container not created (code %s, subcode %s; Meta says try again); retrying unchanged",
                        label, exc.code, exc.subcode,
                    )
                    time.sleep(TRANSIENT_PAUSE_SECONDS * pauses)
                    continue
                if not droppable:
                    raise
                named = _named_feature(exc, droppable)  # a pinned feature is never dropped, even when named
                new = [name for name in NEW_FEATURES if name in droppable]
                if named:
                    names, blame = [named], "refused"
                elif new:
                    names, blame = new, "refused" if len(new) == 1 else "suspected"
                else:
                    names, blame = list(droppable), None  # the last resort blames none and keeps the pinned
                LOG.warning(
                    "%s container refused (code %s, subcode %s); retrying without %s",
                    label, exc.code, exc.subcode, ", ".join(names),
                )
                for name in names:
                    features.pop(name)
                record["dropped"] += names
                pending = {"names": names, "blame": blame, "named": named is not None, "error": str(exc)}
            else:
                if pending and pending["blame"]:
                    record[pending["blame"]] += pending["names"]
                return data, features, record
        raise AssertionError("unreachable")  # pragma: no cover

    @staticmethod
    def _pinned_refusal(exc: MetaAPIError, pinned: frozenset[str], label: str) -> PinnedFieldRefused:
        fields = ", ".join(sorted(PINNED_FIELDS.get(name, name) for name in pinned))
        LOG.warning(
            "%s container refused with only its required fields and %s (code %s, subcode %s); not published without it",
            label, fields, exc.code, exc.subcode,
        )
        return PinnedFieldRefused(
            f"{label} not published: Meta refused its container even with only the required fields and "
            f"{fields}, and a reel never goes out without {fields}. {exc}",
            code=exc.code, subcode=exc.subcode, pinned=sorted(pinned),
        )

    def _upload_uri(self, data: dict) -> tuple[str, str]:
        container_id = str(data["id"])
        uri = str(data.get("uri") or "")
        if not uri.startswith("https://rupload.facebook.com/"):
            uri = f"https://rupload.facebook.com/ig-api-upload/{self.settings.meta_graph_api_version}/{container_id}"
        return container_id, uri

    def _send_video(self, data: dict, staged_path: Path, resumable: bool) -> str:
        """The new container's id; for a direct (resumable) upload the file is sent now."""

        if not resumable:
            return str(data["id"])  # Meta fetches the video from its URL
        container_id, upload_uri = self._upload_uri(data)
        self.upload_video_bytes(container_id, upload_uri, staged_path)
        return container_id

    def create_media_container(
        self,
        video_url: str,
        caption: str,
        thumb_offset_ms: int | None = None,
        trial: bool = False,
        ai_label_required: bool = True,
    ) -> str:
        payload = {"media_type": "REELS", "video_url": video_url, "caption": caption, "share_to_feed": "true"}
        pinned = ("ai_label",) if ai_label_required else ()
        data = self._open_container(payload, self._base_features(thumb_offset_ms, trial, ai_label_required), "Reel", pinned)[0]
        return str(data["id"])

    def create_resumable_container(
        self,
        caption: str,
        thumb_offset_ms: int | None = None,
        ai_label_required: bool = True,
    ) -> tuple[str, str]:
        """Open a reel container whose video is uploaded by us, not fetched from a URL.

        Returns (container_id, upload_uri). Meta documents fewer optional fields
        for resumable reels, so anything rejected is dropped rather than blocking,
        except the AI label while ``ai_label_required`` (a synthetic voice).
        """

        # trial_params is not among the fields Meta documents for resumable uploads,
        # so trials stay on the URL path.
        payload = {"media_type": "REELS", "upload_type": "resumable", "caption": caption}
        pinned = ("ai_label",) if ai_label_required else ()
        features = self._base_features(thumb_offset_ms, False, ai_label_required)
        data = self._open_container(payload, features, "Resumable reel", pinned)[0]
        return self._upload_uri(data)

    def _uploaded_bytes(self, container_id: str) -> int:
        token, _ = self.publish_credentials()
        try:
            data = self._request(
                "GET", container_id, params={"fields": "video_status", "access_token": token}
            )
            phase = (data.get("video_status") or {}).get("uploading_phase") or {}
            return int(phase.get("bytes_transferred") or 0)
        except Exception:
            return 0

    def upload_video_bytes(self, container_id: str, upload_uri: str, video_path: Path, attempts: int = 3) -> None:
        """Send the reel file to Meta's upload host, resuming where a cut-off upload stopped."""

        token, _ = self.publish_credentials()
        size = video_path.stat().st_size
        offset = 0
        last_error = ""
        for attempt in range(1, attempts + 1):
            if offset >= size:
                return  # Meta already has every byte; only the reply was lost
            try:
                with video_path.open("rb") as handle:
                    handle.seek(offset)
                    response = self.session.post(
                        upload_uri,
                        headers={"Authorization": f"OAuth {token}", "offset": str(offset), "file_size": str(size)},
                        data=handle,
                        timeout=max(self.settings.request_timeout_seconds, 120),
                    )
                try:
                    body = response.json()
                except ValueError:
                    body = {}
                if response.status_code < 400 and body.get("success") is True:
                    return
                info = body.get("debug_info") or body.get("error") or {}
                last_error = f"{response.status_code}: {info.get('type', '')} {info.get('message', '')}".strip()
                if response.status_code < 500 and info.get("retriable") is not True:
                    break  # a definite refusal; retrying will not help
            except requests.RequestException as exc:
                last_error = type(exc).__name__
            if attempt < attempts:
                time.sleep(3 * attempt)
                offset = min(self._uploaded_bytes(container_id), size)
        raise MetaAPIError(f"Meta direct upload failed for container {container_id}: {last_error}")

    def connected_instagram_accounts(self) -> list[dict[str, str]]:
        """Return Professional Instagram accounts connected to the token's Pages."""

        if not self.settings.instagram_access_token:
            raise RuntimeError("INSTAGRAM_ACCESS_TOKEN is required to discover connected Instagram accounts")

        data = self._request(
            "GET",
            "me/accounts",
            params={
                "fields": "id,name,instagram_business_account{id,username,account_type}",
                "access_token": self.settings.instagram_access_token,
            },
        )
        accounts: list[dict[str, str]] = []
        for page in data.get("data", []):
            instagram_account = page.get("instagram_business_account") or {}
            instagram_id = instagram_account.get("id")
            if not instagram_id:
                continue
            accounts.append(
                {
                    "page_id": str(page.get("id", "")),
                    "page_name": str(page.get("name", "")),
                    "instagram_ig_user_id": str(instagram_id),
                    "username": str(instagram_account.get("username", "")),
                    "account_type": str(instagram_account.get("account_type", "")),
                }
            )
        return accounts

    def poll_until_ready(self, creation_id: str, timeout_seconds: int = 600, interval_seconds: int = 10) -> dict:
        """Wait for Meta to finish a container. With a run deadline (self.deadline), polling
        stops POLL_DEADLINE_MARGIN_SECONDS before it, after at least one check."""

        token, _ = self.publish_credentials()
        limited = False
        if self.deadline is not None and self.deadline.limited:
            room = self.deadline.left() - POLL_DEADLINE_MARGIN_SECONDS
            if room < timeout_seconds:
                timeout_seconds, limited = max(room, 0.0), True
        deadline = time.time() + timeout_seconds
        checked = False
        while not checked or time.time() < deadline:
            checked = True
            data = self._request(
                "GET",
                creation_id,
                params={
                    "fields": "status,status_code",
                    "access_token": token,
                },
            )
            status_code = str(data.get("status_code", "")).upper()
            if status_code == "FINISHED":
                return data
            if status_code in {"ERROR", "EXPIRED"}:
                raise ContainerFailed(f"Meta container failed: {data}")
            pause = min(interval_seconds, deadline - time.time()) if limited else interval_seconds
            if pause <= 0:
                break
            time.sleep(pause)
        if limited:
            LOG.warning("Stopped polling container %s: the run's time limit is near", creation_id)
            raise TimeoutError(
                f"Stopped waiting for Meta media container {creation_id}: the run's time limit is near"
            )
        raise TimeoutError(f"Timed out waiting for Meta media container {creation_id}")

    def publish_container_response(self, creation_id: str) -> dict:
        """Publish a container; Meta's whole reply. Besides the media ``id`` it may report
        a partial success: ``config_issue`` (e.g. CAPTION_NOT_ATTACHED) or
        ``caption_add_on_attachment_status`` (POLL_CREATION_FAILURE, PROMPT_CREATION_FAILURE)."""

        token, ig_user_id = self.publish_credentials()
        return self._request(
            "POST",
            f"{ig_user_id}/media_publish",
            data={
                "creation_id": creation_id,
                "access_token": token,
            },
        )

    def publish_container(self, creation_id: str) -> str:
        return str(self.publish_container_response(creation_id)["id"])

    def _read_once(self, path: str, label: str, timeout: float = CHECK_TIMEOUT_SECONDS, **params: str) -> dict | None:
        """One short GET without retries, for best-effort reads. Never raises.

        Logs only the error type or HTTP status: the request URL carries the token.
        """

        try:
            token, _ = self.publish_credentials()
            response = self.session.request(
                "GET", f"{self.base_url}/{path}", params={**params, "access_token": token}, timeout=timeout
            )
            if response.status_code >= 400:
                LOG.info("Meta read %s: HTTP %s", label, response.status_code)
                return None
            data = response.json()
        except Exception as exc:
            LOG.info("Meta read %s skipped (%s)", label, type(exc).__name__)
            return None
        return data if isinstance(data, dict) else None

    def trending_music(self) -> list[dict] | None:
        """Trending music from the Audio API, called as scripts/probe_publishing.py does.

        None when the list could not be read (one try, short timeout)."""

        try:
            _token, ig_user_id = self.publish_credentials()
        except Exception as exc:
            LOG.info("Meta read ig_audio skipped (%s)", type(exc).__name__)
            return None
        data = self._read_once(
            "ig_audio", "ig_audio", timeout=AUDIO_LIST_TIMEOUT_SECONDS, audio_type="music", user_id=ig_user_id
        )
        if data is None:
            return None
        tracks = data.get("audio") or data.get("data") or []
        return [track for track in tracks if isinstance(track, dict)] if isinstance(tracks, list) else []

    def verify_features(self, media_id: str, features: dict, publish_reply: dict) -> dict:
        """Read back whether the add-on and the Instagram track really attached.

        At most two short reads; a check that cannot run gives None (unknown).
        """

        checks: dict = {}
        addon = features.get("addon")
        if addon:
            if publish_reply.get("caption_add_on_attachment_status") or publish_reply.get("config_issue") == "CAPTION_NOT_ATTACHED":
                checks["addon_verified"] = False  # Meta already said it did not attach
            elif addon == "poll":
                data = self._read_once(f"{media_id}/poll_attachment", "poll_attachment")
                checks["addon_verified"] = None if data is None or "poll_attachment" not in data else bool(data["poll_attachment"])
            else:
                # fields=id: comment ids only, never commenters' names or text.
                data = self._read_once(f"{media_id}/prompt_response", "prompt_response", fields="id", limit="1")
                checks["addon_verified"] = None if data is None or "data" not in data else data["data"] is not None
        if features.get("audio_id"):
            data = self._read_once(media_id, "media_audio_type", fields="media_audio_type") or {}
            kind = str(data.get("media_audio_type") or "").upper()
            checks["audio_verified"] = True if kind == "MUSIC" else False if kind == "ORIGINAL_SOUND" else None
        return checks

    def recent_media(self, limit: int = 10) -> list[dict] | None:
        """The account's newest posts (id, caption, timestamp), newest first.

        One short GET without retries; None when they cannot be read (never raises)."""

        try:
            _token, ig_user_id = self.publish_credentials()
        except Exception as exc:
            LOG.info("Recent posts not read (%s)", type(exc).__name__)
            return None
        data = self._read_once(
            f"{ig_user_id}/media", "recent media", timeout=RECENT_MEDIA_TIMEOUT_SECONDS,
            fields="caption,timestamp", limit=str(limit),
        )
        if not data or not isinstance(data.get("data"), list):
            return None
        return [item for item in data["data"] if isinstance(item, dict)]

    def read_ai_label(self, media_id: str) -> bool | None:
        """Whether a published reel carries the AI label, as Meta reads it back.

        One short read; None when the API does not expose the field or the read fails.
        """

        data = self._read_once(media_id, "is_ai_generated", fields="is_ai_generated")
        if not data or "is_ai_generated" not in data:
            return None
        value = data["is_ai_generated"]
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        return True if text in {"true", "1"} else False if text in {"false", "0"} else None

    def publish_carousel(self, slide_paths: list[Path], caption: str, slug: str) -> dict:
        """Publish an image carousel (2-10 JPEG slides)."""

        if self.settings.direct_upload and not self.settings.dry_run:
            # Slides are images, which Meta can only fetch from a public URL.
            raise RuntimeError("Carousels need a public media URL and this run has none; retrying next run")
        staged = [self.stage_media(path, f"{slug}-{index:02d}") for index, path in enumerate(slide_paths, start=1)]
        if self.settings.dry_run:
            return {
                "mode": "dry_run",
                "format": "carousel",
                "media_url": staged[0][1] if staged else "",
                "storage_key": staged[0][2] if staged else "",
                "creation_id": f"dryrun_carousel_{slugify(slug)}",
                "instagram_media_id": f"dryrun_media_{slugify(slug)}",
            }
        token, ig_user_id = self.publish_credentials()
        children = []
        for _path, url, _key in staged:
            data = self._request(
                "POST",
                f"{ig_user_id}/media",
                data={"image_url": url, "is_carousel_item": "true", "access_token": token},
            )
            children.append(str(data["id"]))
        for child in children:
            self.poll_until_ready(child, timeout_seconds=180, interval_seconds=3)
        data = self._request(
            "POST",
            f"{ig_user_id}/media",
            data={"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption, "access_token": token},
        )
        creation_id = str(data["id"])
        container_status = self.poll_until_ready(creation_id, timeout_seconds=300, interval_seconds=5)
        media_id = self.publish_container(creation_id)
        result = {
            "mode": "live",
            "format": "carousel",
            "media_url": staged[0][1],
            "storage_key": staged[0][2],
            "creation_id": creation_id,
            "container_status": container_status,
            "instagram_media_id": media_id,
        }
        for staged_path, _url, object_key in staged:
            try:
                self.cleanup_staged_media(staged_path, object_key)
            except Exception as exc:  # pragma: no cover
                result["cleanup_error"] = str(exc)
        return result

    def _stage_cover(self, cover_path: Path | None, slug: str) -> tuple[Path, str, str] | None:
        """Stage the designed cover where Meta can fetch it. Only with a public media URL
        (tunnel); direct uploads keep the thumb_offset frame."""

        if not cover_path or not self.settings.public_media_base_url:
            return None
        try:
            path = Path(cover_path)
            if path.suffix.lower() not in {".jpg", ".jpeg"} or not 0 < path.stat().st_size <= MAX_COVER_BYTES:
                return None
            return self.stage_media(path, f"{slug}-cover")
        except Exception as exc:
            LOG.info("Cover not staged (%s); the thumb_offset frame stays the cover", type(exc).__name__)
            return None

    def publish_reel(
        self,
        render_path: Path,
        caption: str,
        slug: str,
        thumb_offset_ms: int | None = None,
        category: str | None = None,
        *,
        addon: dict | None = None,
        audio: dict | None = None,
        cover_path: Path | None = None,
        audio_name: str = "",
        ai_label_required: bool = True,
    ) -> dict:
        """Publish one reel.

        Optional extras: a normalized caption add-on (app/publishing/addons.py), an
        Instagram track (``audio``: audio_id, audio_volume, video_volume), a cover
        image and a name for the reel's original audio. Each is dropped on its own if
        Meta refuses it. If Meta takes a URL container but cannot finish it, the file
        goes next as a direct upload with the same extras, except the cover and
        trial_params, which need the URL; the cover is suspected only when Meta's status
        names no download failure. If a container still cannot finish, one more goes
        without the new extras (the reel goes out with its own sound).
        ``result["features"]`` records what was applied and verified.

        ``ai_label_required`` (a synthetic voice; pass False only for a voice-free reel)
        pins the AI label: it is never dropped, and if Meta refuses the container with
        nothing else optional left on it, PinnedFieldRefused is raised and nothing is
        published. ``result["ai_label_sent"]`` and ``result["ai_label_read"]`` (Meta's
        read-back: True, False or None when it cannot tell) record the label.
        """

        staged_path, media_url, object_key = self.stage_media(render_path, slug)
        cover = self._stage_cover(cover_path, slug)
        features: dict[str, dict[str, str]] = {}
        if cover:
            features["cover"] = {"cover_url": cover[1]}  # Meta uses it instead of thumb_offset
        if addon:
            features["addon"] = {**addon_params(addon), "caption": caption_for_addon(caption, addon)}
        if audio:
            features["audio"] = {"audio_configuration": json.dumps(audio)}
        elif audio_name:
            features["audio_name"] = {"audio_name": audio_name}
        if self.settings.dry_run:
            return {
                "mode": "dry_run",
                "staged_path": str(staged_path),
                "media_url": media_url,
                "storage_key": object_key,
                "creation_id": f"dryrun_creation_{slugify(slug)}",
                "instagram_media_id": f"dryrun_media_{slugify(slug)}",
                "features": self._applied(features, {"dropped": [], "refused": [], "suspected": []}, audio, addon),
            }

        resumable = not media_url
        trial = self.use_trial_reel(category) and not resumable  # see create_resumable_container
        if resumable:
            payload = {"media_type": "REELS", "upload_type": "resumable", "caption": caption}
        else:
            payload = {"media_type": "REELS", "video_url": media_url, "caption": caption, "share_to_feed": "true"}
        label = "Resumable reel" if resumable else "Reel"
        pinned = ("ai_label",) if ai_label_required else ()
        data, accepted, record = self._open_container(
            payload, {**self._base_features(thumb_offset_ms, trial, ai_label_required), **features}, label, pinned
        )
        creation_id = self._send_video(data, staged_path, resumable)
        try:
            container_status = self.poll_until_ready(creation_id)
        except ContainerFailed as exc:
            if resumable or staged_path.suffix.lower() not in DIRECT_SUFFIXES:
                creation_id, container_status, accepted = self._retry_without_extras(
                    exc, payload, accepted, record, label, pinned, staged_path, resumable
                )
            else:
                # A quick tunnel that does not answer fails as "Media upload has failed"
                # (2207077): send the file itself, with the same extras. The cover goes (Meta
                # would fetch it from the same host; the thumb_offset frame stays the cover),
                # and trial_params (not taken by direct uploads). A failed delivery blames no
                # field; any other failure leaves the cover suspected if the upload finishes.
                LOG.warning("%s %s; uploading the file directly instead", label, exc)
                delivery = bool(DELIVERY_FAILURE.search(str(exc)))
                resumable, trial, media_url, label = True, False, "", "Resumable reel"
                payload = {"media_type": "REELS", "upload_type": "resumable", "caption": caption}
                moved = [name for name in URL_ONLY_FEATURES if name in accepted]
                kept = {name: fields for name, fields in accepted.items() if name not in moved}
                data, accepted, direct_record = self._open_container(payload, kept, label, pinned)
                record["dropped"] += moved
                for key, names in direct_record.items():
                    record[key] += names
                creation_id = self._send_video(data, staged_path, True)
                try:
                    container_status = self.poll_until_ready(creation_id, timeout_seconds=RETRY_READY_SECONDS)
                    if not delivery and "cover" in moved:
                        record["suspected"].append("cover")
                except ContainerFailed as direct_exc:
                    creation_id, container_status, accepted = self._retry_without_extras(
                        direct_exc, payload, accepted, record, label, pinned, staged_path, True
                    )
        reply = self.publish_container_response(creation_id)
        media_id = str(reply["id"])
        applied = self._applied(accepted, record, audio, addon)
        result = {
            "mode": "live",
            "staged_path": str(staged_path),
            "media_url": media_url,
            "storage_key": object_key,
            "creation_id": creation_id,
            "container_status": container_status,
            "trial_reel": trial,
            "upload": "resumable" if resumable else "url",
            "instagram_media_id": media_id,
            "features": applied,
        }
        for field in ("config_issue", "caption_add_on_attachment_status"):
            if reply.get(field):
                result[field] = str(reply[field])  # published, but Meta dropped part of it
        try:
            applied.update(self.verify_features(media_id, applied, reply))
        except Exception as exc:  # pragma: no cover - checks are best-effort by design
            LOG.info("Feature checks skipped (%s)", type(exc).__name__)
        result["ai_label_sent"] = "ai_label" in accepted
        result["ai_label_read"] = None
        if result["ai_label_sent"]:
            try:  # best-effort: the reel is out whatever the read-back says
                result["ai_label_read"] = self.read_ai_label(media_id)
            except Exception as exc:  # pragma: no cover - read_ai_label never raises
                LOG.info("AI label read-back skipped (%s)", type(exc).__name__)
            if result["ai_label_read"] is False:
                LOG.warning("Reel %s went out with the AI label, but Meta reads it back as unlabelled", media_id)
        for staged in [(staged_path, object_key)] + ([(cover[0], cover[2])] if cover else []):
            try:
                self.cleanup_staged_media(*staged)
            except Exception as exc:  # pragma: no cover - cleanup should not void successful publish.
                result["cleanup_error"] = str(exc)
        return result

    def _retry_without_extras(
        self, exc: ContainerFailed, payload: dict, accepted: dict, record: dict[str, list[str]],
        label: str, pinned, staged_path: Path, resumable: bool,
    ) -> tuple[str, dict, dict]:
        """Meta took the container but could not finish it. One more without this package's
        features (NEW_FEATURES), so they never cost the post; they are blamed only if that
        container finishes. Without any of them on it, ``exc`` is raised.

        Returns (creation id, container status, the features the new container carries)."""

        extras = [name for name in NEW_FEATURES if name in accepted]
        if not extras:
            raise exc
        LOG.warning("%s %s; trying once more without %s", label, exc, ", ".join(extras))
        older = {name: fields for name, fields in accepted.items() if name not in extras}
        data, accepted, retry_record = self._open_container(payload, older, label, pinned)
        creation_id = self._send_video(data, staged_path, resumable)
        container_status = self.poll_until_ready(creation_id, timeout_seconds=RETRY_READY_SECONDS)
        record["dropped"] += extras
        record["refused" if len(extras) == 1 else "suspected"] += extras
        for key, names in retry_record.items():
            record[key] += names
        return creation_id, container_status, accepted

    @staticmethod
    def _applied(accepted: dict, record: dict[str, list[str]], audio: dict | None, addon: dict | None) -> dict:
        """The record of optional features: what the container carried and what Meta refused."""

        return {
            "addon": addon["type"] if addon and "addon" in accepted else None,
            "audio_id": str(audio["audio_id"]) if audio and "audio" in accepted else None,
            "cover": "cover" in accepted,
            "audio_name": "audio_name" in accepted,
            "dropped": list(record["dropped"]),
            "refused": list(record["refused"]),
            "suspected": list(record["suspected"]),
        }

"""Open a GitHub issue when posting breaks, and close it once posting works again.

GitHub emails the repo owner about new issues, so this is the account's alarm.
Runs after every automation tick (needs GH_TOKEN with issues: write).

Usage: python scripts/health_issue.py output/last_tick.json
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

LABEL = "posting-broken"
TOKEN_LABEL = "instagram-access-expiring"
WARN_DAYS = 21  # as app/publishing/token_health.py


def gh(*args: str) -> str:
    result = subprocess.run(["gh", *args], capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stderr.strip()[:300])
    return result.stdout


def publish_summary(stats: dict) -> tuple[int, int, list[str]]:
    published = failed = 0
    errors: list[str] = []
    for key, value in stats.items():
        if key.startswith("publish") and isinstance(value, dict):
            published += int(value.get("published") or 0)
            failed += int(value.get("failed") or 0) - int(value.get("missing_media") or 0)
            errors += [str(e) for e in value.get("errors") or []]
        if key.startswith("render") and isinstance(value, dict):
            # Renders that crashed (not reels the quality check rejected) count as failures.
            crashed = len(value.get("render_errors") or []) - int(value.get("rejected") or 0)
            if crashed > 0:
                failed += crashed
                errors += [str(e) for e in value.get("render_errors") or []]
    return published, max(failed, 0), errors


def advice(errors: list[str], crashed: bool) -> str:
    text = " ".join(errors).lower()
    if "is_ai_generated" in text or "ai label" in text:
        return (
            "Meta refused the reel even with nothing optional on it but the AI label (is_ai_generated). "
            "Voiced reels are never posted without the label, so this reel was held back: it is retried on "
            "later runs, after every due reel with fewer failed tries (even ones scheduled after it), and stops "
            "after 3 refusals or once it is 12 hours late. Run the probe (Actions > inspect) to see whether Meta "
            "still takes the field."
        )
    if "190" in text or "token" in text or "session" in text:
        return (
            "Instagram rejected the access token. Make a new long-lived token (steps in FINISH_REPO.md) "
            "and paste it into Settings > Secrets and variables > Actions > INSTAGRAM_ACCESS_TOKEN."
        )
    if "permission" in text or "(#10)" in text or "(#200)" in text:
        return "Meta says the app lost a permission. Re-check the app's Instagram permissions (FINISH_REPO.md)."
    if crashed:
        return "The run crashed before posting. Open the run log linked below for the error."
    return "Publishing failed. It retries automatically; if this stays open for a day, check the run log below."


def token_alert(stats: dict, run_url: str) -> None:
    """Warn weeks before Meta's access for the token runs out; close the warning once renewed."""

    token = stats.get("token")
    if not isinstance(token, dict) or "warn" not in token:
        return  # checked once a day; other runs leave the issue as it is
    open_issues = json.loads(gh("issue", "list", "--label", TOKEN_LABEL, "--state", "open", "--json", "number") or "[]")
    if token["warn"] and not open_issues:
        gh("label", "create", TOKEN_LABEL, "--color", "fbca04", "--description", "Instagram access needs renewing", "--force")
        dates = [token.get("deadline"), token.get("expires"), token.get("data_access_expires")]
        when = min((d for d in dates if d and d != "never"), default="soon")
        what = "The access token" if token.get("deadline_kind") == "token" else "Meta's data access for the token"
        if token.get("valid") is False:
            when, what = "now", "The access token"
        body = "\n\n".join(
            [
                f"{what} used by the posting bot runs out **{'now' if when == 'now' else 'on ' + when}** "
                f"({token.get('days_left', '?')} days left). After that, posting stops until it is renewed.",
                "**What to do (3 minutes):** repeat step 4 of FINISH_REPO.md: in the Graph API Explorer, pick the app, "
                "click Generate Access Token and approve the same permissions, run `python -m app.cli exchange-token`, "
                "and paste the result into Settings > Secrets and variables > Actions > INSTAGRAM_ACCESS_TOKEN.",
                f"Run log: {run_url}",
                "This issue closes itself once the new access is detected.",
            ]
        )
        gh("issue", "create", "--title", f"Renew Instagram access before {when}", "--label", TOKEN_LABEL, "--body", body)
        print("Opened an access-expiring issue.")
    elif not token["warn"]:
        for issue in open_issues:
            gh("issue", "close", str(issue["number"]), "--comment", f"Instagram access renewed. Run log: {run_url}")


def hold_alert(stats: dict, run_url: str) -> bool:
    """The token hold (app/publishing/token_health.py): one alert a day while it lasts.

    Opens the access issue, or comments on the open one, when the run says today's alert
    is due; closes it once the hold is lifted (unless the access runs out soon anyway).
    True while a hold is on, so the other alarms stay quiet: one alert a day, not three.
    """

    hold = stats.get("token_hold")
    if not isinstance(hold, dict):
        return False
    open_issues = None
    if hold.get("cleared"):
        days_left = hold.get("days_left")
        if days_left is None or days_left > WARN_DAYS:
            open_issues = json.loads(gh("issue", "list", "--label", TOKEN_LABEL, "--state", "open", "--json", "number") or "[]")
            for issue in open_issues:
                gh("issue", "close", str(issue["number"]), "--comment",
                   f"Instagram accepts the access token again, so posting has resumed. Run log: {run_url}")
        return False
    if not hold.get("held"):
        return False
    if hold.get("alert"):
        open_issues = json.loads(gh("issue", "list", "--label", TOKEN_LABEL, "--state", "open", "--json", "number") or "[]")
        since = str(hold.get("since") or "")[:10] or "today"
        what = (f"Instagram rejected the access token (error {hold.get('code')}"
                + (f", subcode {hold.get('subcode')}" if hold.get("subcode") else "") + ").")
        steps = ("**What to do (3 minutes):** repeat step 4 of FINISH_REPO.md: in the Graph API Explorer, pick the app, "
                 "click Generate Access Token and approve the same permissions, run `python -m app.cli exchange-token`, "
                 "and paste the result into Settings > Secrets and variables > Actions > INSTAGRAM_ACCESS_TOKEN.")
        if open_issues:
            gh("issue", "comment", str(open_issues[0]["number"]), "--body",
               f"Posting is still on hold (since {since}). {what} Reels are planned but not rendered or posted. "
               f"Run log: {run_url}")
        else:
            gh("label", "create", TOKEN_LABEL, "--color", "fbca04", "--description", "Instagram access needs renewing", "--force")
            body = "\n\n".join([
                f"Posting is on hold since {since}: {what} Nothing is rendered or posted until a working token "
                "is detected; sources, plans, reports and the jobs page keep running.",
                steps,
                "Every run checks the token again; posting resumes by itself and this issue closes once the new "
                "token works. Until then it gets at most one reminder a day.",
                f"Run log: {run_url}",
            ])
            gh("issue", "create", "--title", "Posting is on hold: Instagram rejected the access token",
               "--label", TOKEN_LABEL, "--body", body)
            print("Opened a token-hold issue.")
    return True


def main(status_file: str) -> None:
    run_url = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
    crashed = os.environ.get("TICK_OUTCOME", "success") != "success"
    path = Path(status_file)
    stats = json.loads(path.read_text()) if path.exists() else {}
    published, failed, errors = publish_summary(stats)
    held = hold_alert(stats, run_url)
    broken = (crashed or (failed > 0 and published == 0)) and not held
    open_issues = json.loads(gh("issue", "list", "--label", LABEL, "--state", "open", "--json", "number") or "[]")
    if broken and not open_issues:
        gh("label", "create", LABEL, "--color", "d73a4a", "--description", "Automation could not post", "--force")
        body = "\n\n".join(
            [
                "The posting automation could not publish a reel.",
                f"**What to do:** {advice(errors, crashed)}",
                "Errors:\n```\n" + ("\n".join(errors[:5]) or "(see the run log)") + "\n```",
                f"Run log: {run_url}",
                "This issue closes itself after the next successful post.",
            ]
        )
        gh("issue", "create", "--title", "Instagram posting is failing", "--label", LABEL, "--body", body)
        print("Opened a posting-broken issue.")
    elif published > 0 and not broken:
        for issue in open_issues:
            gh("issue", "close", str(issue["number"]), "--comment", f"Posting works again. Run log: {run_url}")
            print(f"Closed issue #{issue['number']}.")
    if not held:
        token_alert(stats, run_url)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "output/last_tick.json")

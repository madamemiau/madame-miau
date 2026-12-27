"""Publish the post that is due. Commands: check | publish

Instagram itself is the record of what was published, so running twice is safe.
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
API = "https://graph.facebook.com/v27.0"  # Instagram API with Unified Login
ACCOUNT = "madamemiau.vidente"
GRACE_DAYS = 1  # a missed post can still go out the next day


def call(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={
        "Authorization": f"Bearer {os.environ['IG_TOKEN']}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Instagram error {e.code}: {e.read().decode(errors='replace')}")


def norm(text):
    return " ".join((text or "").split())


def due(posts, today, published):
    """Oldest unpublished post dated today or within the grace period."""
    for p in sorted(posts, key=lambda p: p["date"]):
        age = today - date.fromisoformat(p["date"])
        if timedelta(0) <= age <= timedelta(days=GRACE_DAYS) and norm(p["caption"]) not in published:
            return p
    return None


def account():
    found = call(f"{API}/me/assigned_instagram_accounts?fields=id,username")["data"]
    for a in found:
        if a["username"] == ACCOUNT:
            return a["id"]
    raise SystemExit(f"@{ACCOUNT} is not connected to this token ({len(found)} other accounts found)")


def expiry():
    q = urllib.parse.urlencode({"input_token": os.environ["IG_TOKEN"]})
    end = call(f"{API}/debug_token?{q}")["data"].get("expires_at")
    if end is None:
        return "unknown"
    return "never" if end == 0 else f"{date.fromtimestamp(end)}"


def load():
    return json.loads((ROOT / "posts.json").read_text(encoding="utf-8"))


def captions(user):
    recent = call(f"{API}/{user}/media?fields=caption&limit=50")["data"]
    return {norm(m.get("caption")) for m in recent}


def prepare(user, post):
    """Upload to a private container. Unless published, it expires after 24 hours."""
    url = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ['GITHUB_SHA']}/{post['image']}"
    box = call(f"{API}/{user}/media", {"image_url": url, "caption": post["caption"]})["id"]
    for _ in range(30):
        status = call(f"{API}/{box}?fields=status_code")["status_code"]
        if status == "FINISHED":
            return box
        if status != "IN_PROGRESS":
            raise SystemExit(f"Container status: {status}")
        time.sleep(10)
    raise SystemExit("Container was not ready in time")


def check():
    user = account()
    print(f"Connected to @{ACCOUNT}")
    try:
        print(f"Token expires: {expiry()}")
    except SystemExit as e:
        print(f"Token expiry could not be read: {e}")
    print(f"Recent posts read: {len(captions(user))}")
    prepare(user, load()[0])
    print("Test image accepted (not published)")


def publish():
    user = account()
    now = datetime.now(ZoneInfo("America/Sao_Paulo"))
    post = due(load(), now.date(), captions(user))
    if not post:
        print("Nothing to publish")
        return
    media = call(f"{API}/{user}/media_publish", {"creation_id": prepare(user, post)})["id"]
    with (ROOT / "published.log").open("a", encoding="utf-8") as f:
        f.write(f"{now:%Y-%m-%d %H:%M} post {post['id']} media {media}\n")
    print(f"Published post {post['id']}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "check":
        check()
    elif cmd == "publish":
        publish()
    else:
        raise SystemExit(__doc__)

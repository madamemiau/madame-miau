"""Publish the post that is due. Commands: check | publish | refresh FILE

Instagram itself is the record of what was published, so running twice is safe.
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
HOST = "https://graph.instagram.com"
API = f"{HOST}/v27.0"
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
    me = call(f"{API}/me?fields=user_id,username")
    if me["username"] != ACCOUNT:
        raise SystemExit(f"Wrong account: {me['username']}")
    return me["user_id"]


def publish():
    posts = json.loads((ROOT / "posts.json").read_text(encoding="utf-8"))
    user = account()
    recent = call(f"{API}/{user}/media?fields=caption&limit=50")["data"]
    post = due(posts, datetime.now(ZoneInfo("America/Sao_Paulo")).date(), {norm(m.get("caption")) for m in recent})
    if not post:
        print("Nothing to publish")
        return
    url = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ['GITHUB_SHA']}/{post['image']}"
    box = call(f"{API}/{user}/media", {"image_url": url, "caption": post["caption"]})["id"]
    for _ in range(30):
        status = call(f"{API}/{box}?fields=status_code")["status_code"]
        if status == "FINISHED":
            break
        if status != "IN_PROGRESS":
            raise SystemExit(f"Container status: {status}")
        time.sleep(10)
    else:
        raise SystemExit("Container was not ready in time")
    media = call(f"{API}/{user}/media_publish", {"creation_id": box})["id"]
    with (ROOT / "published.log").open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now(ZoneInfo('America/Sao_Paulo')):%Y-%m-%d %H:%M} post {post['id']} media {media}\n")
    print(f"Published post {post['id']}")


def refresh(out):
    q = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": os.environ["IG_TOKEN"]})
    new = call(f"{HOST}/refresh_access_token?{q}")
    Path(out).write_text(new["access_token"])
    print(f"Token valid for {new['expires_in'] // 86400} days")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "check":
        account()
        print(f"Connected to @{ACCOUNT}")
    elif cmd == "publish":
        publish()
    elif cmd == "refresh":
        refresh(sys.argv[2])
    else:
        raise SystemExit(__doc__)

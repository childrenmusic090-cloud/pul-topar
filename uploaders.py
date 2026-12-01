import os, time, requests
import config

# ------------------------------------------------------------------ YouTube
_PRINTED = []

def _yt_token():
    if not _PRINTED:
        _PRINTED.append(1)
        print(f"[yt] secret lengths: client_id={len(config.YT_CLIENT_ID)} (expected ~72), "
              f"client_secret={len(config.YT_CLIENT_SECRET)} (expected ~35), "
              f"refresh_token={len(config.YT_REFRESH_TOKEN)} (expected ~100+)")
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data=dict(
        client_id=config.YT_CLIENT_ID, client_secret=config.YT_CLIENT_SECRET,
        refresh_token=config.YT_REFRESH_TOKEN, grant_type="refresh_token"))
    if r.status_code != 200:
        raise RuntimeError(f"Google token error HTTP {r.status_code}: {r.text[:300]}")
    return r.json()["access_token"]

def upload_youtube(path, title, description, tags, shorts=True, publish_at=None):
    token = _yt_token()
    if shorts and "#shorts" not in description.lower():
        description += "\n#Shorts"
    status = {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
    if publish_at:      # upload now, go public automatically at the chosen time (UTC, ISO 8601)
        status = {"privacyStatus": "private", "publishAt": publish_at, "selfDeclaredMadeForKids": False}
    meta = {"snippet": {"title": title[:100], "description": description[:4900],
                        "tags": [t.lstrip("#") for t in tags][:15], "categoryId": "10",
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": status}
    size = os.path.getsize(path)
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos",
                      params={"uploadType": "resumable", "part": "snippet,status"},
                      headers={"Authorization": f"Bearer {token}",
                               "X-Upload-Content-Length": str(size),
                               "X-Upload-Content-Type": "video/mp4"},
                      json=meta, timeout=60)
    r.raise_for_status()
    with open(path, "rb") as f:
        up = requests.put(r.headers["Location"], data=f, timeout=600,
                          headers={"Content-Type": "video/mp4", "Content-Length": str(size)})
    up.raise_for_status()
    return up.json()["id"]

def yt_status(video_ids):
    """Real state of our own videos (works for private/scheduled ones too): privacy, schedule, views, likes."""
    out = {}
    if not video_ids:
        return out
    token = _yt_token()
    for i in range(0, len(video_ids), 50):
        r = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=30,
                         headers={"Authorization": f"Bearer {token}"},
                         params=dict(part="status,statistics", id=",".join(video_ids[i:i + 50])))
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        for v in r.json().get("items", []):
            st, sx = v.get("status", {}), v.get("statistics", {})
            out[v["id"]] = dict(privacy=st.get("privacyStatus"), publish_at=st.get("publishAt"),
                                upload=st.get("uploadStatus"), reject=st.get("rejectionReason"),
                                failure=st.get("failureReason"), views=int(sx.get("viewCount", 0)),
                                likes=int(sx.get("likeCount", 0)))
    return out

def yt_channel():
    token = _yt_token()
    r = requests.get("https://www.googleapis.com/youtube/v3/channels", timeout=30,
                     headers={"Authorization": f"Bearer {token}"}, params=dict(part="snippet,statistics", mine="true"))
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    items = r.json().get("items", [])
    if not items:
        raise RuntimeError("no channel found for this account")
    it = items[0]
    sx = it.get("statistics", {})
    return dict(title=it["snippet"].get("title", ""), subs=int(sx.get("subscriberCount", 0)),
                views=int(sx.get("viewCount", 0)), videos=int(sx.get("videoCount", 0)),
                hidden=bool(sx.get("hiddenSubscriberCount")))

def set_thumbnail(video_id, path):
    """Needs a phone-verified channel (youtube.com/verify)."""
    token = _yt_token()
    with open(path, "rb") as f:
        r = requests.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                          params={"videoId": video_id, "uploadType": "media"},
                          headers={"Authorization": f"Bearer {token}", "Content-Type": "image/jpeg"},
                          data=f, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")

# ---------------------------------------------------------------- Instagram
def upload_instagram(path, caption):
    """Reels upload straight from the local file (resumable upload, no public URL needed)."""
    tok = config.IG_ACCESS_TOKEN
    r = requests.post(f"{config.GRAPH}/{config.IG_USER_ID}/media", timeout=60, data=dict(
        media_type="REELS", upload_type="resumable", caption=caption[:2200],
        share_to_feed="true", access_token=tok))
    r.raise_for_status()
    j = r.json()
    cid, uri = j["id"], j["uri"]
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        up = requests.post(uri, data=f, timeout=600, headers={
            "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)})
    up.raise_for_status()
    for _ in range(40):                      # wait until Instagram finishes processing
        s = requests.get(f"{config.GRAPH}/{cid}", timeout=30,
                         params={"fields": "status_code,status", "access_token": tok}).json()
        code = s.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram processing failed: {s}")
        time.sleep(6)
    else:
        raise RuntimeError("Instagram processing timeout")
    p = requests.post(f"{config.GRAPH}/{config.IG_USER_ID}/media_publish", timeout=60,
                      data=dict(creation_id=cid, access_token=tok))
    p.raise_for_status()
    return p.json()["id"]

# -------------------------------------------------------------------- stats
def yt_stats(video_ids):
    if not config.YOUTUBE_API_KEY or not video_ids:
        return {}
    r = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=30, params=dict(
        part="statistics", id=",".join(video_ids[:50]), key=config.YOUTUBE_API_KEY))
    r.raise_for_status()
    return {v["id"]: (int(v["statistics"].get("viewCount", 0)),
                      int(v["statistics"].get("likeCount", 0))) for v in r.json().get("items", [])}

def ig_stats(media_id):
    r = requests.get(f"{config.GRAPH}/{media_id}", timeout=30, params=dict(
        fields="like_count,comments_count", access_token=config.IG_ACCESS_TOKEN))
    r.raise_for_status()
    j = r.json()
    return 0, int(j.get("like_count", 0))

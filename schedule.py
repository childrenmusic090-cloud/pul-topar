"""Chooses WHEN a video goes public. Explore several hours first, then favour the hour
that earned the most views (explore/exploit). Uploads are scheduled with YouTube's publishAt."""
import random, datetime
import config, db

def pick_publish_time(kind="long", now=None):
    now = now or datetime.datetime.utcnow()
    scores = db.hour_scores(kind)
    taken = set(db.future_pub_slots())
    hours = list(config.PUBLISH_HOURS_UTC)
    n_total = sum(n for _, n in scores.values())
    if n_total < 12 or random.random() < 0.25:        # explore: least-tested hours first
        hours.sort(key=lambda h: (scores.get(h, (0, 0))[1], random.random()))
    else:                                             # exploit: best average views first
        hours.sort(key=lambda h: -scores.get(h, (0, 0))[0])
    for h in hours:
        for add_days in (0, 1):
            dt = now.replace(hour=h, minute=0, second=0, microsecond=0) + datetime.timedelta(days=add_days)
            if dt < now + datetime.timedelta(minutes=90):
                continue
            iso = dt.strftime("%Y-%m-%dT%H:00:00Z")
            if iso not in taken:
                return dt, iso
    dt = now + datetime.timedelta(hours=3)
    return dt, dt.strftime("%Y-%m-%dT%H:00:00Z")

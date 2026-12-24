"""Choose complete tracks, using microseconds to preserve ffprobe boundaries."""
import random
from .language import VI
from decimal import Decimal


def fill(first, pool, times, low, high, rng, fallback=()):
    start = times[first]
    if start > high:
        return None
    if start >= low:
        return (first,)
    candidates = [p for p in pool if p != first and times[p] <= high-start]
    rng.shuffle(candidates)
    # Exhaust source 2 first, retaining all partial combinations for fallback.
    extra = [p for p in fallback if p != first and times[p] <= high-start]
    rng.shuffle(extra)
    candidates.extend(extra)
    remaining = sum(times[p] for p in candidates)
    # Keep one predecessor per reachable sum. Each pass uses a file at most once.
    states = {start: None}
    for p in candidates:
        if not states or max(states) + remaining < low:
            return None
        remaining -= times[p]
        for s in (sorted(states, reverse=True) if p in fallback else tuple(states)):
            t = s + times[p]
            if t > high or t in states:
                continue
            states[t] = (s, p)
            if t >= low:
                tracks = []
                while t != start:
                    t, track = states[t]
                    tracks.append(track)
                return (first, *reversed(tracks))
            if len(states) > 250000:
                raise ValueError("Quá nhiều tổ hợp. Hãy mở rộng khoảng thời lượng hoặc giảm số file." if VI else "Too many combinations. Widen the duration range or use fewer tracks.")


def plan(primary, secondary, taken, number, minutes, rng=None):
    rng = rng or random.Random()
    pool = primary if secondary is None else secondary
    starts = list(set(primary) - set(taken))
    rng.shuffle(starts)
    if len(starts) < number:
        raise ValueError("Không đủ audio mở đầu chưa dùng ở nguồn 1." if VI else "Not enough unused opening tracks in source 1.")
    low, high = (v * 60_000_000 for v in minutes)
    if low > high:
        raise ValueError("Thời lượng tối thiểu phải nhỏ hơn hoặc bằng tối đa." if VI else "Minimum duration must not exceed maximum duration.")
    times = {p: int(Decimal(str(v))*1000000) for p,v in {**primary, **pool}.items() if v and v > 0}
    pool = [p for p in pool if p in times]
    fallback = set(primary).intersection(times).difference(pool)
    groups = []
    for first in starts:
        group = fill(first, pool, times, low, high, rng, fallback) if first in times else None
        if group:
            groups.append(group)
            if len(groups) == number:
                return groups
    if not VI:
        raise ValueError(f"Only {len(groups)}/{number} videos fit the duration range. No videos added.")
    source = "nguồn 1" if secondary is None else "cả hai nguồn"
    raise ValueError(f"Không đủ audio phù hợp ở {source} để ghép trong khoảng "
                     f"{minutes[0]}–{minutes[1]} phút. Chỉ ghép được {len(groups)}/{number} video. "
                     "Chưa thêm video nào.")

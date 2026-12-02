LIMIT = 3
_counts = {}


def allow(key):
    _counts[key] = _counts.get(key, 0) + 1
    return _counts[key] <= LIMIT

"""Isolated diagnostic fixture. Each call uses a fresh list as its history."""


def ingest(entry, keys, history, version="A"):
    pending = []
    for raw in keys:
        key = raw.strip()
        if not key or key in history or key in pending:
            return False
        if version == "A" or (version == "B" and entry == "replay"):
            history.append(key)
        else:
            pending.append(key)
    if version == "C" and len(pending) == 1:
        return False
    history.extend(pending)
    return True

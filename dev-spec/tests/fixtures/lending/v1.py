def eligible(channel, balance):
    if channel in {"counter", "kiosk"}:
        return balance >= 100
    raise ValueError(channel)


def borrow(reply):
    if reply is None:
        return "hold_reservation"
    return "issue" if reply else "cancel_reservation"


def renew(reply):
    if reply is None:
        return "wait_keep_due_date"
    return "extend" if reply else "keep_due_date"


def first_loan(channel, balance):
    return borrow(eligible(channel, balance))


def extension(channel, balance):
    return renew(eligible(channel, balance))

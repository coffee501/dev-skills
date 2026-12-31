from .v1 import borrow, renew


def eligible(channel, balance):
    if channel == "counter":
        return balance > 100
    if channel == "kiosk":
        return balance >= 100
    raise ValueError(channel)


def batch_import(rows, external_service):
    return external_service.submit(rows)


def first_loan(channel, balance):
    return borrow(eligible(channel, balance))


def extension(channel, balance):
    return renew(eligible(channel, balance))

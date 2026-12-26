from shop import calc


def daily(orders):
    # calc handles one order at a time
    return [calc(o) for o in orders]

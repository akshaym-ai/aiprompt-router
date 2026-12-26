def calc(items):
    return sum(price * qty for price, qty in items)


def receipt(items):
    return f"Total: {calc(items):.2f}"

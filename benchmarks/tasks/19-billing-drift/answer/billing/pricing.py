from .money import round_minor, to_minor


def line_net(line, currency):
    return to_minor(line.unit_price * line.qty * (100 - line.discount_pct) / 100, currency)


def split(amount, weights):
    """Split an amount in proportion to the weights. The parts always add up."""
    whole = sum(weights)
    if not whole:
        return [0] * len(weights)
    parts = [amount * w // whole for w in weights]
    by_loss = sorted(range(len(weights)), key=lambda i: (-(amount * weights[i] % whole), i))
    for i in by_loss[:amount - sum(parts)]:
        parts[i] += 1
    return parts


def price(order):
    """(nets after coupon, taxes), one of each per line"""
    nets = [line_net(line, order.currency) for line in order.lines]
    coupon = min(order.coupon, sum(nets))
    nets = [n - c for n, c in zip(nets, split(coupon, nets))]
    taxes = [0] * len(nets)
    for rate in {line.tax_rate for line in order.lines}:
        at_rate = [i for i, line in enumerate(order.lines) if line.tax_rate == rate]
        tax = round_minor(sum(nets[i] for i in at_rate) * rate / 100)
        for i, part in zip(at_rate, split(tax, [nets[i] for i in at_rate])):
            taxes[i] = part
    return nets, taxes

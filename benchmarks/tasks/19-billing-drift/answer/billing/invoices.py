from .clock import local_day
from .models import Invoice
from .pricing import price


def make_invoice(order):
    nets, taxes = price(order)
    return Invoice(
        order_id=order.id,
        customer=order.customer,
        timezone=order.timezone,
        currency=order.currency,
        day=local_day(order.placed_at, order.timezone),
        placed_at=order.placed_at,
        quantities=[line.qty for line in order.lines],
        nets=nets,
        taxes=taxes,
    )

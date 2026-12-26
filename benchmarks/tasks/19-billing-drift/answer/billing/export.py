from .money import format_minor


def invoice_text(invoice):
    rows = [f"Invoice {invoice.order_id}  {invoice.day}"]
    for i, (net, tax) in enumerate(zip(invoice.nets, invoice.taxes), 1):
        rows.append(f"line {i}: {format_minor(net, invoice.currency)} + tax {format_minor(tax, invoice.currency)}")
    rows.append(f"total: {format_minor(invoice.total, invoice.currency)}")
    return "\n".join(rows)

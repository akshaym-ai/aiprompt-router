def page_count(total, size):
    return total // size


def page(items, number, size):
    """Items on page `number` (1-based). Empty list if the page does not exist."""
    if number < 1 or number > page_count(len(items), size):
        return []
    start = (number - 1) * size
    return items[start:start + size]

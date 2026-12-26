DEFAULT_SIZE = 20
MAX_SIZE = 100


def page_size(asked=None):
    """Between 1 and 100. 20 if nothing was asked for."""
    if asked is None:
        return DEFAULT_SIZE
    return max(1, min(asked, MAX_SIZE))

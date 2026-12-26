def check(n):
    if n < 0:
        raise ValueError(f"recieved a negative number: {n}")
    return n

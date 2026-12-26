import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from checklib import load, raises, run  # noqa: E402, F401

shop, report = load("shop"), load("report")


def renamed():
    return shop.total_price([(2, 3)]) == 6 and not hasattr(shop, "calc") and not hasattr(report, "calc")


def still_works():
    return report.daily([[(1, 2)], [(3, 1)]]) == [2, 3] and shop.receipt([(1.5, 2)]) == "Total: 3.00"


run(renamed, still_works)

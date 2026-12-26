from datetime import timezone
from zoneinfo import ZoneInfo


def local_day(moment, zone):
    """UTC datetime -> 'YYYY-MM-DD' where the customer is"""
    return moment.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(zone)).strftime("%Y-%m-%d")

"""Account for consumption in local calendar periods."""

from datetime import date, datetime, time, timedelta

PREVIOUS = {"today": "yesterday", "week": "last_week", "month": "last_month"}
PERIODS = ("today", "week", "month", "year", "total")


def rollover(book, day):
    previous = date.fromisoformat(book.get("date", day.isoformat()))
    if previous != day:
        book["yesterday"] = (
            book.get("today", 0) if day - previous == timedelta(days=1) else None
        )
        book["today"] = 0
        if previous.isocalendar()[:2] != day.isocalendar()[:2]:
            monday = day - timedelta(days=day.weekday())
            book["last_week"] = (
                book.get("week", 0) if previous >= monday - timedelta(days=7) else None
            )
            book["week"] = 0
        if (previous.year, previous.month) != (day.year, day.month):
            prior = day.replace(day=1) - timedelta(days=1)
            book["last_month"] = (
                book.get("month", 0)
                if previous.replace(day=1) == prior.replace(day=1)
                else None
            )
            book["sample_seconds"] = book["sample_cost"] = 0
            book["month"] = 0
        if previous.year != day.year:
            book["year"] = 0
    book["date"] = day.isoformat()


class Ledger:
    def __init__(self, book, power, threshold):
        self.book = book
        self.power = power
        self.threshold = threshold / 1000
        self.last = None
        self.running = None

    def update(self, now, value, rate):
        book = self.book
        if self.last:
            start, old, price = self.last
            if old is not None and price is not None:
                if self.power:
                    while start.timestamp() < now.timestamp():
                        midnight = datetime.combine(
                            start.date() + timedelta(days=1), time.min, now.tzinfo
                        )
                        end = min(midnight.timestamp(), now.timestamp())
                        rollover(book, start.date())
                        seconds = end - start.timestamp()
                        self.charge(old * seconds / 3600 * price, seconds)
                        start = midnight
                elif value is not None:
                    self.charge(
                        max(0, value - old) * price,
                        max(0, now.timestamp() - start.timestamp()),
                    )
        rollover(book, now.date())
        self.last = now, value, rate
        if self.power:
            if value is None or rate is None:
                self.running = None
            elif value > self.threshold:
                if self.running is None:
                    self.running = 0
            elif self.running is not None:
                book["cycle"] = self.running
                self.running = None

    def charge(self, amount, seconds):
        self.book["sample_seconds"] = self.book.get("sample_seconds", 0) + seconds
        self.book["sample_cost"] = self.book.get("sample_cost", 0) + amount
        for key in PERIODS:
            self.book[key] = self.book.get(key, 0) + amount
        if self.running is not None:
            self.running += amount


def snapshot(book, now):
    """Use actual spend plus observed cost per second for the rest of this month."""
    result = {key: book.get(key, 0) for key in PERIODS}
    result.update({key: book.get(key) for key in PREVIOUS.values()})
    result["projected_month"] = None
    seconds = book.get("sample_seconds", 0)
    if seconds >= 86400:
        first = (now.date().replace(day=28) + timedelta(days=4)).replace(day=1)
        remaining = (
            datetime.combine(first, time.min, now.tzinfo).timestamp() - now.timestamp()
        )
        result["projected_month"] = (
            result["month"] + book["sample_cost"] * remaining / seconds
        )
    return comparisons(result)


def comparisons(result):
    for current, prior in PREVIOUS.items():
        previous = result[prior]
        result[current + "_difference"] = (
            None if previous is None else result[current] - previous
        )
    return result


def combined(rows):
    """Sum loaded appliances only, never silently omit unknown history."""
    result = {}
    for key in (*PERIODS, *PREVIOUS.values(), "projected_month"):
        values = [row[key] for row in rows]
        result[key] = sum(values) if values and None not in values else None
    return comparisons(result)


def summary(rows, budget):
    """Combine one currency and rank by spend, including negative credits."""
    result = combined(rows)
    result["appliance_count"] = len(rows)
    hourly = [row.get("hourly") for row in rows]
    result["hourly"] = sum(hourly) if hourly and None not in hourly else None
    rates = {row.get("rate") for row in rows}
    result["rate"] = rates.pop() if len(rates) == 1 else None
    result["monthly_budget"] = budget or None
    result["budget_remaining"] = budget - result["month"] if budget and rows else None
    result["budget_percent"] = (
        result["month"] / budget * 100 if budget and rows else None
    )
    leaders = sorted(
        rows, key=lambda row: (-row["month"], row["name"].casefold(), row["source"])
    )
    result["top_five"] = [
        {"name": row["name"], "source": row["source"], "cost": round(row["month"], 6)}
        for row in leaders[:5]
    ]
    return result

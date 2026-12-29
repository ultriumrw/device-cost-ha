"""Account for consumption in local calendar periods."""

from datetime import date, datetime, time, timedelta

PERIODS = ("today", "week", "month", "year", "total")


def rollover(book, day):
    previous = date.fromisoformat(book.get("date", day.isoformat()))
    if previous != day:
        book["yesterday"] = (
            book.get("today", 0) if day - previous == timedelta(days=1) else 0
        )
        book["today"] = 0
        if previous.isocalendar()[:2] != day.isocalendar()[:2]:
            book["week"] = 0
        if (previous.year, previous.month) != (day.year, day.month):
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
                        self.charge(old * (end - start.timestamp()) / 3600 * price)
                        start = midnight
                elif value is not None:
                    self.charge(max(0, value - old) * price)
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

    def charge(self, amount):
        for key in PERIODS:
            self.book[key] = self.book.get(key, 0) + amount
        if self.running is not None:
            self.running += amount

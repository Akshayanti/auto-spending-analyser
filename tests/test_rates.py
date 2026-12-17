import io
from datetime import date

import pytest

from spending_analyser import money
from spending_analyser.money import convert, daily_rates

YEARS = {
    2025: "Date|1 EUR|100 INR\n30.12.2025|24.000|23.000\n31.12.2025|25.000|24.000\n",
    2026: "Date|1 EUR|100 INR\n02.01.2026|20.000|22.000\n05.01.2026|10.000|21.000\n",
}


@pytest.fixture
def downloads(monkeypatch):
    urls = []

    def urlopen(url, timeout):
        urls.append(url)
        return io.BytesIO(YEARS[int(url[-4:])].encode())

    monkeypatch.setattr(money.urllib.request, "urlopen", urlopen)
    return urls


def test_each_day_has_its_own_rate(downloads, tmp_path):
    days = [date(2026, 1, d) for d in (1, 2, 4, 5)]
    rates = daily_rates(days, tmp_path)
    # 1 January is a holiday and 4 January 2026 a Sunday.
    assert [rates[d]["EUR"] for d in days] == [25, 20, 20, 10]
    assert rates[days[0]]["INR"] == 0.24
    daily_rates(days, tmp_path)
    assert len(downloads) == 2, "rates that cannot change are not downloaded again"


def test_amounts_use_the_rate_of_their_day():
    rates = {
        date(2026, 1, 2): {"CZK": 1.0, "EUR": 20.0},
        date(2026, 1, 5): {"CZK": 1.0, "EUR": 10.0},
    }
    amounts = [(date(2026, 1, 2), 100.0), (date(2026, 1, 5), 100.0)]
    assert convert(amounts, "CZK", ["EUR", "CZK", "XXX"], rates) == ["€15"]
    assert convert([(date(2026, 1, 9), 1.0)], "CZK", ["EUR"], rates) == []


def test_offline_leaves_conversions_out(monkeypatch, tmp_path):
    def urlopen(url, timeout):
        raise OSError

    monkeypatch.setattr(money.urllib.request, "urlopen", urlopen)
    assert daily_rates([date(2026, 1, 2)], tmp_path) == {}

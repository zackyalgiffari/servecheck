from servecheck.pricing import Offer, PriceBook


def _o(key, provider, n, usd):
    return Offer(key, provider, f"{key}x{n}", n, usd, "r", True, "test", "http://x", "2026-12-18")


def test_offer_round_trips_through_dict():
    o = Offer("h100", "A", "x", 8, 80.0, "r", None, "test", "http://x", "t", kind="marketplace")
    assert Offer.from_dict(o.as_dict()) == o


BOOK = PriceBook(
    [_o("h100", "A", 1, 3.0), _o("h100", "B", 1, 2.5), _o("h100", "A", 8, 16.0), _o("l4", "C", 2, 1.6)], "2026-12-18"
)


def test_exact_count_preferred_and_cheapest():
    q = BOOK.quote("h100", 1)
    assert q.offer.provider == "B" and q.usd_per_hour == 2.5 and not q.estimated_from_per_gpu


def test_exact_count_wins_even_when_per_gpu_is_cheaper():
    # 8x at $16 is $2/GPU, cheaper than the 1x offers, but a real 1-GPU instance is preferred.
    assert BOOK.quote("h100", 1).usd_per_hour == 2.5


def test_falls_back_to_per_gpu_price():
    q = BOOK.quote("h100", 4)
    assert q.estimated_from_per_gpu and q.usd_per_hour == 8.0  # $2/GPU from the 8x instance
    q = BOOK.quote("l4", 1)
    assert q.estimated_from_per_gpu and q.usd_per_hour == 0.8


def test_provider_filter_and_missing():
    assert BOOK.quote("h100", 1, ["A"]).usd_per_hour == 3.0
    assert BOOK.quote("h100", 1, ["C"]) is None
    assert BOOK.quote("mi355x", 1) is None


def test_providers_and_keys():
    assert BOOK.providers() == ["A", "B", "C"]
    assert BOOK.gpu_keys() == {"h100", "l4"}

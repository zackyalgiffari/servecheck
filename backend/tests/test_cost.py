import pytest

from servecheck import cost


def test_effective_concurrency_capped_by_running():
    assert cost.effective_concurrency(64, 20) == 20
    assert cost.effective_concurrency(8, 100) == 8


def test_throughput_and_cost():
    tok_s = cost.throughput_tok_s(8, 100, 20.0)  # 8 requests, 20 ms per token each
    assert tok_s == pytest.approx(400.0)
    # $2/hour at 400 tok/s = 1.44M tok/hour -> $1.389 per million
    assert cost.usd_per_million_tokens(2.0, tok_s) == pytest.approx(2.0 / 1.44)


def test_per_user_and_margin():
    assert cost.per_user_tok_s(25.0) == pytest.approx(40.0)
    assert cost.with_margin(40.0, 10.0) == pytest.approx(44.0)


@pytest.mark.parametrize("bad", [0, -1])
def test_rejects_non_positive(bad):
    with pytest.raises(ValueError, match="positive"):
        cost.throughput_tok_s(8, 8, bad)
    with pytest.raises(ValueError, match="positive"):
        cost.usd_per_million_tokens(1.0, bad)

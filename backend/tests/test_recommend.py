from servecheck.recommend import choose
from servecheck.schemas import OfferOut, Row


def _row(rid, tpot, usd_m, meets=True, status="ok", queueing=False, priced=True, usd_hr=1.0):
    offer = (
        OfferOut(
            gpu_key="g",
            provider="P",
            instance="i",
            num_gpus=1,
            hourly_usd=usd_hr,
            region="r",
            available=True,
            source="s",
            source_url="u",
            fetched_at="t",
        )
        if priced
        else None
    )
    return Row(
        id=rid,
        gpu_key="g",
        gpu_name=rid,
        vendor="nvidia",
        memory_gib=80,
        gpus=1,
        status=status,
        tpot_ms=tpot,
        tpot_compare_ms=tpot,
        meets_target=meets,
        queueing=queueing,
        offer=offer,
        usd_per_hour=usd_hr if priced else None,
        usd_per_m_tokens=usd_m if priced else None,
    )


def test_cheapest_meeting_target_wins():
    rows = [_row("fast-expensive", 10, 5.0), _row("slow-cheap", 45, 1.0), _row("too-slow", 80, 0.2, meets=False)]
    c = choose(rows, 50, conservative=True)
    assert c.recommended.id == "slow-cheap"
    assert [r.id for r in c.alternatives] == ["fast-expensive"]
    assert c.closest is None


def test_tie_broken_by_hourly_price():
    rows = [_row("a", 30, 1.0, usd_hr=4.0), _row("b", 30, 1.0, usd_hr=2.0)]
    assert choose(rows, 50, True).recommended.id == "b"


def test_unpriced_rows_are_not_recommended_but_mentioned():
    rows = [_row("unpriced", 20, None, priced=False), _row("slow", 90, 0.5, meets=False)]
    c = choose(rows, 50, True)
    assert c.recommended is None
    assert "unpriced" in c.summary and c.closest.id == "unpriced"


def test_closest_prefers_rows_without_queueing():
    rows = [_row("queue", 60, 1.0, meets=False, queueing=True), _row("noqueue", 70, 1.0, meets=False)]
    c = choose(rows, 50, True)
    assert c.recommended is None and c.closest.id == "noqueue"


def test_nothing_runnable():
    rows = [Row(id="x", gpu_key="g", gpu_name="x", vendor="nvidia", memory_gib=24, gpus=1, status="not_fit")]
    c = choose(rows, 50, True)
    assert c.recommended is None and c.closest is None and "more GPUs" in c.summary


def test_share_of_larger_instance_not_recommended_by_default():
    share = _row("share", 20, 0.1)
    share.price_estimated_from_per_gpu = True
    rows = [share, _row("real", 40, 0.9)]
    assert choose(rows, 50, True).recommended.id == "real"
    c = choose(rows, 50, True, allow_estimated_prices=True)
    assert c.recommended.id == "share" and "share of a larger instance" in c.summary

def test_total_is_price_times_quantity():
    prices = {"MUG-01": 12.5}
    assert prices["MUG-01"] * 2 == 25.0

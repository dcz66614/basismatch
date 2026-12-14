"""Independent Decimal oracle v1, PROJECT_BOOK §§6.1–6.6."""

from decimal import Decimal, localcontext
from math import prod

ZERO = Decimal(0)
ONE = Decimal(1)


def ref_dividend_contribution(basis, d, w):
    with localcontext(prec=28):
        return {"price": ZERO, "gross_total": d, "net_total": d * (ONE - w)}[basis]


def ref_local_return(price, basis, d, w, fee_basis, f):
    with localcontext(prec=28):
        dividend = ref_dividend_contribution(basis, d, w)
        return price + dividend - (f if fee_basis == "net" else ZERO)


def ref_fx_convert(local, fx_start, fx_end):
    with localcontext(prec=28):
        return (ONE + local) * fx_end / fx_start - ONE


def ref_geometric(returns):
    with localcontext(prec=28):
        return prod((ONE + r for r in returns), start=ONE) - ONE


def ref_normalize_row(row_dict, contract_dict, target_dict):
    local = ref_local_return(
        row_dict["price_return"], target_dict["return_basis"],
        row_dict["gross_dividend_yield"], row_dict["withholding_tax_rate"],
        target_dict["fee_basis"], row_dict["fee_drag"],
    )
    if contract_dict["currency"] == target_dict["base_currency"]:
        return local
    return ref_fx_convert(local, row_dict["fx_rate_start"], row_dict["fx_rate_end"])


def _stages(row, source, target):
    price = row["price_return"]
    d, w = row["gross_dividend_yield"], row["withholding_tax_rate"]
    source_fee = row["fee_drag"] if source["fee_basis"] == "net" else ZERO
    target_fee = row["fee_drag"] if target["fee_basis"] == "net" else ZERO
    basis = target["return_basis"]
    dividend = ref_dividend_contribution(basis, d, w)
    original = row["period_return"]
    if source["return_basis"] == basis:
        a = b = original
    else:
        source_tax = d * w if source["return_basis"] == "net_total" else ZERO
        a = price + (ZERO if basis == "price" else d) - source_tax - source_fee
        b = price + dividend - source_fee
    c = price + dividend - target_fee
    base = c
    if source["currency"] != target["base_currency"]:
        base = ref_fx_convert(c, row["fx_rate_start"], row["fx_rate_end"])
    return original, a, b, c, base


def _totals(rows, source, target):
    # R-01 and book §6.4 require geometric endpoints at every stage.
    columns = list(zip(*(_stages(row, source, target) for row in rows), strict=True))
    totals = [ref_geometric(column) for column in columns]
    return totals + [totals[-1]]


def ref_waterfall(strategy_rows, benchmark_rows, s_contract, b_contract, target):
    with localcontext(prec=28):
        strategy = _totals(strategy_rows, s_contract, target)
        benchmark = _totals(benchmark_rows, b_contract, target)
        spreads = [s - b for s, b in zip(strategy, benchmark, strict=True)]
        effects = [after - before for before, after in zip(spreads, spreads[1:])]
        return {"spreads": spreads, "effects": effects}


def ref_source_spread(strategy_rows, benchmark_rows):
    """Geometric starting point, publishable as raw spread only for like currencies."""
    with localcontext(prec=28):
        return (ref_geometric(row["period_return"] for row in strategy_rows)
                - ref_geometric(row["period_return"] for row in benchmark_rows))

"""Invariants for an active reservation keyed by order reference."""
import pytest

from orderflow.inventory import Warehouse, allocate_order, release_order


def line(sku, quantity):
    return {"sku": sku, "quantity": quantity}


def test_split_lines_can_exhaust_stock_exactly():
    warehouse = Warehouse({"A": 5})
    assert allocate_order(warehouse, "R1", [line("A", 2), line("A", 3)])
    assert warehouse == Warehouse({"A": 0}, {"R1": {"A": 5}})
    release_order(warehouse, "R1")
    assert warehouse == Warehouse({"A": 5})


def test_one_over_limit_rejects_all_lines_without_partial_reservation():
    warehouse = Warehouse({"A": 5, "B": 4})
    items = [line("A", 3), line("B", 2), line("A", 3)]
    accepted = allocate_order(warehouse, "R1", items)
    assert warehouse == Warehouse({"A": 5, "B": 4})
    assert accepted is False


@pytest.mark.parametrize("stock", [3, 10], ids=["exhausted", "spare"])
def test_retry_of_same_totals_never_debits_twice(stock):
    warehouse = Warehouse({"A": stock})
    assert allocate_order(warehouse, "R1", [line("A", 1), line("A", 2)])
    assert allocate_order(warehouse, "R1", [line("A", 3)])
    assert warehouse == Warehouse({"A": stock - 3}, {"R1": {"A": 3}})
    release_order(warehouse, "R1")
    assert warehouse == Warehouse({"A": stock})


def test_existing_reference_cannot_be_replaced_by_another_basket():
    warehouse = Warehouse({"A": 5, "B": 4})
    assert allocate_order(warehouse, "R1", [line("A", 2)])
    accepted = allocate_order(warehouse, "R1", [line("B", 1)])
    assert warehouse == Warehouse({"A": 3, "B": 4}, {"R1": {"A": 2}})
    assert accepted is False
    release_order(warehouse, "R1")
    assert warehouse == Warehouse({"A": 5, "B": 4})


def test_invalid_last_line_cannot_debit_first_line():
    warehouse = Warehouse({"A": 5, "B": 4})
    with pytest.raises(ValueError, match="Quantity must be positive"):
        allocate_order(warehouse, "R1", [line("A", 2), line("B", 0)])
    assert warehouse == Warehouse({"A": 5, "B": 4})


def test_double_release_does_not_restore_another_orders_stock():
    warehouse = Warehouse({"A": 5})
    assert allocate_order(warehouse, "R1", [line("A", 2)])
    assert allocate_order(warehouse, "R2", [line("A", 3)])
    release_order(warehouse, "R1")
    release_order(warehouse, "R1")
    assert warehouse == Warehouse({"A": 2}, {"R2": {"A": 3}})
    release_order(warehouse, "R2")
    assert warehouse == Warehouse({"A": 5})

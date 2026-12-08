"""
Tests for restocking API endpoints.
"""
import pytest

import main


@pytest.fixture(autouse=True)
def clear_submitted_orders():
    """Submitted orders live in a module-level list, so reset it around each
    test to keep tests independent of each other."""
    main.submitted_restock_orders.clear()
    yield
    main.submitted_restock_orders.clear()


class TestRestockRecommendations:
    """Test suite for the restocking recommendations endpoint."""

    def test_zero_budget_recommends_nothing_but_reports_max_budget(self, client):
        """With no budget there is nothing to buy, but the slider still needs a max."""
        response = client.get("/api/restocking/recommendations?budget=0")
        assert response.status_code == 200

        data = response.json()
        assert data["items"] == []
        assert data["total_cost"] == 0
        assert data["max_budget"] > 0

    def test_recommendations_never_exceed_budget(self, client):
        """The total cost must stay within the budget for any budget."""
        for budget in (500, 5000, 10000, 20000):
            data = client.get(f"/api/restocking/recommendations?budget={budget}").json()
            assert data["total_cost"] <= budget
            assert sum(i["total_cost"] for i in data["items"]) == pytest.approx(data["total_cost"])

    def test_recommendations_are_ordered_by_urgency(self, client):
        """Items with the biggest shortfall come first."""
        data = client.get("/api/restocking/recommendations?budget=100000").json()
        shortfalls = [i["shortfall"] for i in data["items"]]
        assert len(shortfalls) > 1
        assert shortfalls == sorted(shortfalls, reverse=True)

    def test_max_budget_covers_every_shortfall(self, client):
        """Budget equal to max_budget fully covers every recommended item."""
        max_budget = client.get("/api/restocking/recommendations?budget=0").json()["max_budget"]
        data = client.get(f"/api/restocking/recommendations?budget={max_budget}").json()
        assert len(data["items"]) > 0
        assert all(i["fully_covered"] for i in data["items"])

    def test_item_structure(self, client):
        """Each recommendation has the fields the frontend needs."""
        data = client.get("/api/restocking/recommendations?budget=100000").json()
        item = data["items"][0]
        for field in ("sku", "name", "category", "quantity_on_hand", "forecasted_demand",
                      "shortfall", "unit_cost", "recommended_quantity", "total_cost",
                      "lead_time_days", "fully_covered"):
            assert field in item

    def test_items_with_enough_stock_are_not_recommended(self, client):
        """PSU-501 has more stock than forecasted demand, so it is skipped."""
        data = client.get("/api/restocking/recommendations?budget=100000").json()
        assert "PSU-501" not in [i["sku"] for i in data["items"]]

    def test_negative_budget_returns_400(self, client):
        """A negative budget is invalid input."""
        response = client.get("/api/restocking/recommendations?budget=-1")
        assert response.status_code == 400


class TestRestockOrders:
    """Test suite for submitting and listing restocking orders."""

    def test_create_order_returns_201(self, client):
        """A valid order is created with server-computed totals and lead time."""
        response = client.post("/api/restocking/orders", json={
            "items": [{"sku": "WDG-001", "quantity": 10}, {"sku": "SNR-420", "quantity": 5}]
        })
        assert response.status_code == 201

        order = response.json()
        assert order["order_number"].startswith("RST-")
        assert order["status"] == "Submitted"
        assert order["total_value"] == pytest.approx(10 * 42.50 + 5 * 54.00)
        # Slowest item decides the lead time (Actuators 14 days, Sensors 7 days)
        assert order["lead_time_days"] == 14
        assert order["expected_delivery"] > order["submitted_date"]

    def test_submitted_order_appears_in_list(self, client):
        """An order that was submitted can be read back, newest first."""
        client.post("/api/restocking/orders", json={"items": [{"sku": "WDG-001", "quantity": 1}]})
        client.post("/api/restocking/orders", json={"items": [{"sku": "SNR-420", "quantity": 1}]})

        orders = client.get("/api/restocking/orders").json()
        assert len(orders) == 2
        assert orders[0]["order_number"] == "RST-0002"

    def test_no_orders_initially(self, client):
        """The list starts empty."""
        assert client.get("/api/restocking/orders").json() == []

    def test_empty_order_returns_400(self, client):
        """An order without items is rejected."""
        response = client.post("/api/restocking/orders", json={"items": []})
        assert response.status_code == 400

    def test_unknown_sku_returns_400(self, client):
        """A SKU that is not a restocking candidate is rejected."""
        response = client.post("/api/restocking/orders", json={"items": [{"sku": "NOPE-1", "quantity": 1}]})
        assert response.status_code == 400

    def test_non_positive_quantity_returns_400(self, client):
        """Zero or negative quantities are rejected."""
        for quantity in (0, -3):
            response = client.post("/api/restocking/orders", json={"items": [{"sku": "WDG-001", "quantity": quantity}]})
            assert response.status_code == 400

    def test_malformed_body_returns_422(self, client):
        """A body that does not match the model is rejected by Pydantic."""
        response = client.post("/api/restocking/orders", json={"wrong": "shape"})
        assert response.status_code == 422

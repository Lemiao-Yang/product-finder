import json
from pathlib import Path
from typing import Literal

Category = Literal["clothing", "electronics", "groceries", "accessories"]
DATASET = Path(__file__).with_name("data") / "dataset.json"


def load_products():
    with DATASET.open(encoding="utf-8") as file:
        return json.load(file)


def filter_product(
    name: str | None = None,
    category: Category | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    color: str | None = None,
) -> list[dict]:
    """Find products matching all supplied filters. Price bounds are inclusive."""
    matches = []
    for product in load_products():
        if name is not None and product["name"] != name:
            continue
        if category is not None and product["category"] != category:
            continue
        if min_price is not None and product["price"] < min_price:
            continue
        if max_price is not None and product["price"] > max_price:
            continue
        if color is not None and product.get("color") != color:
            continue
        matches.append(product)
    return matches

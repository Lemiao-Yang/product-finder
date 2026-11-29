import asyncio
from typing import Literal
import json

def filter_product(
    name: str | None,
    category: Literal["clothing", "electronics", "groceries", "accessories"] | None,
    min_price: int | None,
    max_price: int | None,
)->list[dict]:
    with open("./data/dataset.json", "r", encoding="utf-8") as f:
        product = json.load(f)
    
    filtered = []
    for p in product:
        if name is not None and p["name"] != name:
            continue
        if category is not None and p["category"] != category:
            continue
        if min_price is not None and p["price"] < min_price:
            continue
        if max_price is not None and p["price"] > max_price:
            continue
        filtered.append(p)
    
    return filtered



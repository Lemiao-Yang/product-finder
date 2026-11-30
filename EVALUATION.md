# Product Finder agent evaluation

## Dataset and method

| All clothing | 0, 5, 7, 8 | Category extraction |
| Clothing under $50 | 0, 7 | Category and price filters applied together |
| Clothing from $44.50 to $45.00 inclusive | 0 | Decimal price bounds and inclusion at the limit |
| Electronics at or below $60 | 4 | Price wording and category extraction |
| Clothing under $1 | None | Empty results and a clear explanation |
| UBC Hoodie at or below $40 | None | Exact product name combined with a price that excludes it |
| Groceries at or below $4.99 | 9, 10 | Rounding to $5 would incorrectly include almond milk |
| Clothing follow-up after removing the $50 cap | 5, 8 | Updated session filters and an inclusive $75 minimum |

## Metrics

- **Exact Match** compares sorted product IDs with the expected IDs. It checks whether the agent and filter selected the correct products.
- **G-Eval · Catalog accuracy** requires every returned product to be paired with its exact price. Empty results require a clear, scoped no-results statement. Missing products, wrong prices, and unsupported inventory claims fail.
- **G-Eval · Request fulfillment** checks whether the returned rows and the answer respect the product name, category, price bounds, and updated follow-up filters. For the $40 UBC Hoodie case, a no-results answer still fails this check if the API returned other items under $40.

Both G-Eval checks use Gemini 3.5 Flash-Lite in strict mode. Each case scores 1 for a pass or 0 for a fail on each check. Record the pass rates separately for each prompt iteration. Rerun the baseline with the same strict settings before comparing old and new prompts.

## prompt iterations

1. Call filter_product for product searches. Report the matching products and prices, or say there are no matches.
2. Treat “under $50” as max_price=50, including $50.
3. Start a new search with the request’s filters. For a follow-up, start with the current session filters, apply the requested changes, and pass all active filters.

sometimes the agent pass in the filters even though user removes the chip. This need to be taken into account.

## Reproduce the evaluation

From the repository root, set `GOOGLE_API_KEY` in the backend terminal and start the service:

```sh
python -m pip install -r backend/requirements.txt
python -m uvicorn main:app --app-dir backend --port 1234
```

In a second terminal, set `GOOGLE_API_KEY` for the judge and run:

```sh
python -m pip install deepeval
python evaluation/eval_suite.py
```

To evaluate the deployed API, run `python evaluation/eval_suite.py https://YOUR-SERVICE.run.app`. The suite pauses for 35 seconds between cases to reduce quota errors. If the service or judge hits a limit, use the unscored count in the output and rerun after the quota window clears.

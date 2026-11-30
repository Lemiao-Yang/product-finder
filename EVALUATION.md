# Product Finder agent evaluation

## Dataset and method

The [golden dataset](evaluation/golden_dataset.json) contains eight cases with expected product IDs, tool filters, and answer keywords. The [evaluation script](evaluation/eval_suite.py) sends each case to the live search API. Independent cases use fresh sessions. The follow-up case searches for clothing under $50, removes the maximum-price filter, and then asks which items cost at least $75 in the same session.

| Case | Expected product IDs | What it tests |
| --- | --- | --- |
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
- **Tool Filters** checks the tool name and exact arguments against the expected filters. This catches a missing or extra constraint even when the product IDs happen to agree.
- **Keywords** checks for expected product names or an accepted no-results phrase in the written answer. Matching ignores case and punctuation.
- **G-Eval** uses Gemini 3.5 Flash-Lite to compare the answer with the rows returned by the API. The judge checks for missing products, incorrect prices, invented details, and a clear explanation for empty results. The passing threshold is 0.90.

Exact Match, Tool Filters, and Keywords are deterministic. G-Eval measures the quality of the summary separately. A summary can faithfully describe the returned rows even if the agent selected the wrong rows, so both the selection and the summary need to be scored.

## Baseline and prompt iterations

Keep the agent model, catalog, endpoint, dataset, judge model, judge instructions, and threshold the same. Restart the backend after changing the prompt. Apply the changes cumulatively to see what each one adds.

| Run | Prompt change | Cases targeted | Exact Match pass rate | Tool Filters pass rate | Keyword pass rate | G-Eval pass rate and mean |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline | Ask the agent to call `filter_product` for product searches and summarize the returned names and prices. | Starting point for all cases | Pending | Pending | Pending | Pending |
| Iteration 1 | Add the example `under $50 → max_price=50` and state that both price bounds are inclusive. | Price wording, decimals, and boundary values | Pending | Pending | Pending | Pending |
| Iteration 2 | Tell the agent to pass all active filters and use the current session filters for follow-ups. | Combined constraints and chip removal | Pending | Pending | Pending | Pending |

If the baseline scores 100%, add or tighten a case and rerun the baseline and both iterations with that same updated dataset. Report the number of scored and unscored cases alongside each pass rate.

## Observed results and conclusions

One live run scored the **clothing under $1** response **1.00** on G-Eval. The backend later reported a Gemini request-per-minute limit. That run did not establish a complete, comparable baseline or iteration score.

- **Best-performing change:** Pending complete runs. Record which change improved the targeted cases most, with the before-and-after scores and a representative prompt.
- **Worst-performing change:** Pending complete runs. Record the change that regressed or helped least, and identify the case and metric affected.
- **Evaluation drift:** Pending repeat measurements. Rerun the same prompt version with the same dataset and judge settings. Compare IDs, answer wording, and judge scores case by case. If the IDs are identical but the answer changes, a score change may reflect wording or factual differences. If both the IDs and answer are identical but the judge score changes, record that as judge variability. Track quota errors separately as unscored cases.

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

To evaluate the deployed API, run `python evaluation/eval_suite.py https://YOUR-SERVICE.run.app`. The suite pauses for 20 seconds between cases to reduce quota errors. If the service or judge hits a limit, use the unscored count in the output and rerun after the quota window clears.

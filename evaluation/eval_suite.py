import json
import os
import re
import sys
from pathlib import Path
from time import sleep
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4

CASE_DELAY_SECONDS = 20


def missing_keywords(answer, keywords):
    def words(text):
        return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "

    answer_words = words(answer)
    return [group for group in keywords if not any(words(phrase) in answer_words for phrase in group)]


def api_request(base_url, path, payload, method):
    return Request(
        base_url.rstrip("/") + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method=method,
    )


def search(base_url, session, prompt):
    request = api_request(base_url, "/api/search", {**session, "message": prompt}, "POST")
    with urlopen(request, timeout=90) as response:
        for line in response:
            event = json.loads(line)
            if event["type"] == "error":
                raise RuntimeError(event["message"])
            if event["type"] == "result":
                return event
    raise RuntimeError("The API returned no search result.")


def main(base_url):
    from deepeval.metrics import ExactMatchMetric, GEval
    from deepeval.models import GeminiModel
    from deepeval.test_case import LLMTestCase, SingleTurnParams
    from google.genai.errors import APIError

    cases = json.loads(Path(__file__).with_name("golden_dataset.json").read_text())
    exact = ExactMatchMetric()
    judge = GEval(
        name="Catalog accuracy",
        evaluation_steps=[
            "For nonempty results, require every returned product to be named with its exact price.",
            "Score below 9 out of 10 if the answer omits a product or price, reports a wrong price, "
            "mentions a product outside the results as a match, or invents a catalog detail.",
            "For empty results, require a clear no-results answer without invented matches or prices.",
        ],
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT, SingleTurnParams.CONTEXT],
        model=GeminiModel(model="gemini-3.5-flash-lite"),
        threshold=0.9,
    )

    exact_passes = filter_passes = keyword_passes = judge_passes = 0
    judge_scores = []
    judge_unavailable = False
    api_errors = 0
    for index, case in enumerate(cases):
        if index:
            print(f"Waiting {CASE_DELAY_SECONDS}s before the next case to stay within Gemini quota.", flush=True)
            sleep(CASE_DELAY_SECONDS)
        prompt = case["prompt"]
        session = {"user_id": "evaluation", "session_id": str(uuid4())}
        try:
            if "setup" in case:
                search(base_url, session, case["setup"])
                update = api_request(
                    base_url, "/api/constraints", {**session, "constraints": case["constraints"]}, "PATCH"
                )
                with urlopen(update, timeout=90) as response:
                    if json.load(response)["constraints"] != case["constraints"]:
                        raise RuntimeError("The API did not save the requested filters.")
            result = search(base_url, session, prompt)
        except (RuntimeError, URLError, TimeoutError, json.JSONDecodeError) as error:
            api_errors += 1
            print(f"{prompt}\n  Product search error: {error}\n  Case: unscored")
            continue
        rows = result["products"]
        actual_ids = sorted(product["id"] for product in rows)
        tool = result["tool"] or {}
        actual_filters = tool.get("parameters")
        filters_match = tool.get("name") == "filter_product" and actual_filters == case["expected_filters"]
        filter_passes += filters_match
        missing = missing_keywords(result["response"], case["keywords"])
        keyword_passes += not missing
        exact.measure(LLMTestCase(
            input=prompt,
            actual_output=json.dumps(actual_ids),
            expected_output=json.dumps(sorted(case["ids"])),
        ))
        exact_passes += int(exact.is_successful())
        print(f"{prompt}\n  IDs {actual_ids} (expected {case['ids']})")
        print(f"  Tool filters: {actual_filters} (expected {case['expected_filters']}, "
              f"{'passed' if filters_match else 'failed'})")
        print(f"  Keywords: {'missing ' + str(missing) if missing else 'passed'}")
        if judge_unavailable:
            print("  Judge: unscored")
            continue
        try:
            judge.measure(LLMTestCase(
                input=prompt,
                actual_output=result["response"],
                context=[json.dumps([
                    {key: row[key] for key in ("name", "price", "category")}
                    for row in rows
                ])],
            ))
        except (APIError, TimeoutError) as error:
            if isinstance(error, APIError) and error.code not in {429, 503}:
                raise
            judge_unavailable = True
            print("  Judge: unscored (Gemini quota, availability, or timeout)")
            continue
        judge_passes += int(judge.is_successful())
        judge_scores.append(judge.score)
        print(f"  Judge {judge.score:.2f}: {judge.reason}")

    total = len(cases)
    completed = total - api_errors
    print(f"Exact match: {exact_passes}/{completed}")
    print(f"Tool filters: {filter_passes}/{completed}")
    print(f"Keywords: {keyword_passes}/{completed}")
    if api_errors:
        print(f"Product search: {api_errors}/{total} cases unscored due to API errors.")
    scored = len(judge_scores)
    if scored:
        print(f"G-Eval: {judge_passes}/{scored} scored cases passed; mean {sum(judge_scores) / scored:.2f}")
    if scored < total:
        print(f"G-Eval: {total - scored}/{total} unscored. Rerun to complete the evaluation.")
    return int(any(passes != total for passes in (exact_passes, filter_passes, keyword_passes, judge_passes)))


if __name__ == "__main__":
    if not os.getenv("GOOGLE_API_KEY"):
        sys.exit("Set GOOGLE_API_KEY to run the Gemini judge.")
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:1234"))

import json
import os
import sys
from pathlib import Path
from time import sleep
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from deepeval.metrics import GEval
from deepeval.models import GeminiModel
from deepeval.test_case import SingleTurnParams

CASE_DELAY_SECONDS = 35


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


def build_metrics():
    judge_model = GeminiModel(model="gemini-3.5-flash-lite")
    answer_params = [SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT, SingleTurnParams.CONTEXT]
    accuracy = GEval(
        name="Catalog accuracy",
        evaluation_steps=[
            "For nonempty results, pair every returned product with its exact catalog price. "
            "Accept equivalent formats such as $45 and $45.00.",
            "Fail for any missing product or price, mispaired price, extra product presented as a match, "
            "or factual claim unsupported by the catalog rows.",
            "For empty results, require an explicit no-results statement. Fail if the answer implies "
            "that a match exists or makes a broader inventory claim than the search can support.",
        ],
        evaluation_params=answer_params,
        model=judge_model,
        strict_mode=True,
    )
    fulfillment = GEval(
        name="Request fulfillment",
        evaluation_steps=[
            "Identify the requested product name, category, and price bounds. For a follow-up, "
            "start with the supplied active filters and apply the changes requested in the question.",
            "Treat price bounds as inclusive, so under $50 means $50 or less in this app.",
            "Check every returned product in the context against the resulting constraints. "
            "Fail if any row violates a constraint, even if the written answer sounds correct.",
            "Require the answer to address that search. Fail if it reinstates a removed filter, "
            "claims matches when the result list is empty, or claims no matches when qualifying rows were returned.",
        ],
        evaluation_params=answer_params,
        model=judge_model,
        strict_mode=True,
    )
    return [accuracy, fulfillment]


def main(base_url):
    from deepeval.metrics import ExactMatchMetric
    from deepeval.test_case import LLMTestCase
    from google.genai.errors import APIError

    cases = json.loads(Path(__file__).with_name("golden_dataset.json").read_text())
    exact = ExactMatchMetric()
    judges = build_metrics()
    exact_passes = 0
    judge_results = {judge.name: [] for judge in judges}
    judge_unavailable = False
    api_errors = 0
    print(f"Product Finder evaluation · {len(cases)} cases · {CASE_DELAY_SECONDS}s between cases")
    for index, case in enumerate(cases):
        if index:
            sleep(CASE_DELAY_SECONDS)
        prompt = case["prompt"]
        print(f"\n[{index + 1:02d}] {prompt}", flush=True)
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
            print(f"  [UNSCORED] {error}")
            continue
        rows = result["products"]
        actual_ids = sorted(product["id"] for product in rows)
        exact.measure(LLMTestCase(
            input=prompt,
            actual_output=json.dumps(actual_ids),
            expected_output=json.dumps(sorted(case["ids"])),
        ))
        exact_passed = exact.is_successful()
        exact_passes += int(exact_passed)
        failed = not exact_passed
        unscored = False
        scores = [f"Exact {exact.score:.2f}"]
        answer = result["response"]
        print(f"  Answer: {' '.join(answer.split()) or '(empty)'}")
        if failed:
            print(f"  IDs: {actual_ids} (expected {case['ids']})")
        judge_input = prompt
        if "constraints" in case:
            judge_input += f"\nActive filters before this question: {json.dumps(case['constraints'])}"
        answer_case = LLMTestCase(
            input=judge_input,
            actual_output=result["response"],
            context=[json.dumps([
                {key: row[key] for key in ("name", "price", "category")}
                for row in rows
            ])],
        )
        for judge in judges:
            if judge_unavailable:
                unscored = True
                continue
            try:
                judge.measure(answer_case)
            except (APIError, TimeoutError) as error:
                if isinstance(error, APIError) and error.code not in {429, 503}:
                    raise
                judge_unavailable = True
                unscored = True
                print("  Gemini judge unavailable. Remaining judge scores are unscored.")
                continue
            passed = judge.is_successful()
            failed = failed or not passed
            judge_results[judge.name].append((judge.score, passed))
            scores.append(f"{judge.name} {judge.score:.2f}" + (" (fail)" if not passed else ""))
        status = "FAIL" if failed else "UNSCORED" if unscored else "PASS"
        print(f"  [{status}] " + " | ".join(scores))

    total = len(cases)
    completed = total - api_errors
    print(f"\nSummary\nExact Match: {exact_passes}/{completed}")
    if api_errors:
        print(f"Product search: {api_errors}/{total} cases unscored due to API errors.")
    all_passed = exact_passes == total
    for name, results in judge_results.items():
        scored = len(results)
        passes = sum(passed for _, passed in results)
        mean = f", mean {sum(score for score, _ in results) / scored:.2f}" if scored else ""
        missing = f", {total - scored} unscored" if scored < total else ""
        print(f"{name}: {passes}/{scored}{mean}{missing}")
        all_passed = all_passed and passes == total
    return int(not all_passed)


if __name__ == "__main__":
    if not os.getenv("GOOGLE_API_KEY"):
        sys.exit("Set GOOGLE_API_KEY to run the Gemini judge.")
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:1234"))

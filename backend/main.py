import asyncio
import json
import logging
import os
from contextlib import aclosing
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from google.adk.events import Event, EventActions
from google.genai.types import Content, Part
from pydantic import BaseModel, ConfigDict, FiniteFloat

from agent import runner
from tools import Category, filter_product, load_products

app = FastAPI()
logger = logging.getLogger(__name__)
frontend = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/frontend", StaticFiles(directory=frontend, html=True), name="frontend")
SEARCH_TIMEOUT_SECONDS = 30
GEMINI_BUSY = "Gemini is busy right now. Please try again in a moment."


class SessionRequest(BaseModel):
    user_id: str
    session_id: str


class ChatRequest(SessionRequest):
    message: str


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    category: Category | None = None
    min_price: FiniteFloat | None = None
    max_price: FiniteFloat | None = None
    color: str | None = None


class FilterRequest(SessionRequest):
    constraints: Filters


async def get_session(request, create=False):
    keys = dict(app_name=runner.app_name, user_id=request.user_id, session_id=request.session_id)
    session = await runner.session_service.get_session(**keys)
    if session is None and create:
        session = await runner.session_service.create_session(**keys)
    return session


async def save_filters(session, filters):
    # Replace the whole filter object so removed chips stay removed.
    await runner.session_service.append_event(
        session,
        Event(
            author="user",
            invocation_id=str(uuid4()),
            actions=EventActions(state_delta={"constraints": filters}),
        ),
    )


async def agent_events(user_id, session_id, message):
    events = runner.run_async(user_id=user_id, session_id=session_id, new_message=message)
    try:
        async with asyncio.timeout(SEARCH_TIMEOUT_SECONDS), aclosing(events):
            async for event in events:
                if event.error_code in {"UNAVAILABLE", "503"}:
                    raise HTTPException(status_code=503, detail=GEMINI_BUSY)
                if event.error_code in {"RESOURCE_EXHAUSTED", "429"}:
                    raise HTTPException(status_code=429, detail="Gemini quota reached. Wait about a minute and try again.")
                yield event
    except TimeoutError as error:
        raise HTTPException(status_code=504, detail="Gemini took too long. Please try again.") from error


async def search_events(request):
    has_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    uses_vertex = os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").lower() in {"true", "1"}
    if not has_key and not uses_vertex:
        raise HTTPException(status_code=503, detail="Gemini API key is missing. Set GOOGLE_API_KEY and restart the server.")

    yield {"type": "stage", "stage": "parsing_intent"}
    session = await get_session(request, create=True)
    filters = session.state.get("constraints", {})
    products = filter_product(**filters) if "constraints" in session.state else []
    tool = None
    calls = {}
    answer = ""
    message = Content(role="user", parts=[Part(text=request.message)])

    async for event in agent_events(request.user_id, session.id, message):
        if event.error_code:
            raise RuntimeError(event.error_code)

        for call in event.get_function_calls():
            if call.name == "filter_product":
                calls[call.id] = call.args or {}
                yield {"type": "stage", "stage": "executing_tool"}

        for result in event.get_function_responses():
            if result.name != "filter_product" or result.id not in calls:
                continue
            rows = (result.response or {}).get("result")
            if not isinstance(rows, list):
                raise RuntimeError("The filter did not return products.")
            products = rows
            filters = Filters(**calls[result.id]).model_dump(exclude_none=True)
            tool = {"name": result.name, "parameters": filters}

        if event.is_final_response() and event.content:
            answer += "".join(part.text for part in event.content.parts or [] if part.text and not part.thought)

    if tool:
        await save_filters(await get_session(request), filters)

    yield {
        "type": "result",
        "session_id": session.id,
        "response": answer,
        "tool": tool,
        "products": products,
        "constraints": filters,
        "catalog": load_products(),
    }


@app.post("/chat")
async def chat(request: ChatRequest):
    async for event in search_events(request):
        if event["type"] == "result":
            return {key: event[key] for key in ("session_id", "response", "tool", "products")}


@app.post("/api/search")
async def search(request: ChatRequest):
    async def stream():
        try:
            async for event in search_events(request):
                yield json.dumps(event) + "\n"
        except HTTPException as error:
            yield json.dumps({"type": "error", "message": error.detail}) + "\n"
        except Exception:
            logger.exception("Product search failed")
            yield json.dumps({"type": "error", "message": "Search failed. Check the server log."}) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.patch("/api/constraints")
async def update_constraints(request: FilterRequest):
    session = await get_session(request)
    if session is None:
        raise HTTPException(status_code=404, detail="Search session not found.")

    filters = request.constraints.model_dump(exclude_none=True)
    products = filter_product(**filters)
    await save_filters(session, filters)
    return {"constraints": filters, "products": products}

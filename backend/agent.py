from google.adk.agents import Agent
from google.adk.runners import InMemoryRunner
from google.adk.tools import FunctionTool
from google.genai.types import GenerateContentConfig, ThinkingConfig

from tools import filter_product

agent = Agent(
    model="gemini-3.5-flash-lite",
    name="ProductFinder",
    generate_content_config=GenerateContentConfig(
        thinking_config=ThinkingConfig(thinking_level="LOW"),
    ),
    instruction="""
Find products using filter_product. Current filters: {constraints?}
For a new search, use the request's filters. For a follow-up, start with the
current filters above and apply the requested changes. Ignore older filters.
Pass all active filters. Treat "under $50" as max_price=50, including $50.
Report only matching products and their prices, or say there are no matches.
""".strip(),
    tools=[FunctionTool(filter_product)],
)

runner = InMemoryRunner(agent=agent, app_name="agent")

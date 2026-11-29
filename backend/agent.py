from tools import filter_product

import asyncio
from google.adk.agents import Agent
from google.adk.tools import FunctionTool
from google.adk.runners import InMemoryRunner
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from google.genai.types import Content, Part

filter_product = FunctionTool(filter_product)

agent = Agent(
    model="gemini-2.5-flash",
    name="ProductFinder",
    description='''
        You are a shopping assistant. Use filter_product to fetch product information.
    ''',
    instruction='''
        You are a shopping assistant.
        - If user asks about product and provide information like restricting
        max price, min price, category and name, call filter_product.
        - Otherwise, reject to answer.
        when returning a product, report name, category, .
    ''',
    tools=[filter_product]
)

runner = InMemoryRunner(agent=agent, app_name="agent")

'''async def run_dialogue():
    session_id = "session_1"
    user_id = "user_1"
    
    await runner.session_service.create_session(
        app_name=runner.app_name,
        user_id=user_id,
        session_id=session_id
    )

    while True:
        user_input = input("User: ")

        if user_input.lower().strip() in ["exit", "quit"]:
            break

        if not user_input.strip():
            continue

        content = Content(
            role="user",
            parts=[Part(text=user_input)]
        )

        async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=content
        ):
            if event.is_final_response() and event.content:
                for part in event.content.parts or []:
                    if part.text:
                        print(f"Agent: {part.text}")
                        
    '''
    


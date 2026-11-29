from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from pydantic import BaseModel

from google.genai.types import Content, Part

from agent import runner

app = FastAPI()

frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/frontend", StaticFiles(directory=frontend_dir, html=True), name="frontend")

class ChatRequest(BaseModel):
    user_id: str
    session_id: str
    message: str


@app.post("/chat")
async def chat(request: ChatRequest):

    session = await runner.session_service.get_session(
        app_name=runner.app_name,
        user_id=request.user_id,
        session_id=request.session_id
    )

    if session is None:
        session = await runner.session_service.create_session(
            app_name=runner.app_name,
            user_id=request.user_id,
            session_id=request.session_id
        )
        
    content = Content(
        role="user",
        parts=[Part(text=request.message)]
    )
    response = ""
    
    async for event in runner.run_async(user_id=request.user_id, session_id=request.session_id, new_message=content):
        if event.is_final_response() and event.content:
            for part in event.content.parts or []:
                if part.text:
                    response += part.text

    return {
        "session_id": session.id,
        "response": response
    }
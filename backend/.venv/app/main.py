from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from app.config import get_settings
import asyncio
from dotenv import load_dotenv
import os
import time
from livekit.api.access_token import AccessToken, VideoGrants



# loads .env from backend folder
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

# settings = get_settings()
# print("LIVEKIT_URL:", settings.LIVEKIT_URL)
# print("LIVEKIT_API_KEY:", settings.LIVEKIT_API_KEY)
# print("LIVEKIT_API_SECRET:", settings.LIVEKIT_API_SECRET)


app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- Models ----
class TokenRequest(BaseModel):
    room_name: str
    identity: str

class SessionRequest(BaseModel):
    room_name: str

# ---- Health Check ----
@app.get("/health")
def health():
    return {"ok": True}

# ---- Token Endpoint ----
@app.post("/token")
def token(req: TokenRequest):
    s = get_settings()

    # Create AccessToken with proper API
    at = AccessToken(s.LIVEKIT_API_KEY, s.LIVEKIT_API_SECRET)
    
    # Set identity using the proper method
    at.with_identity(req.identity)
    
    # Add room join permission using VideoGrants
    grants = VideoGrants(room_join=True, room=req.room_name)
    at.with_grants(grants)

    jwt = at.to_jwt()
    return {"token": jwt, "url": s.LIVEKIT_URL}
    
# ---- Agent Guard ----
agent_running_by_room: dict[str, bool] = {}

# ---- Transcript Storage ----
transcripts_by_room: dict[str, list[dict]] = {}

# ---- Session Endpoint ----
@app.post("/session")
async def session(req: SessionRequest):
    if agent_running_by_room.get(req.room_name):
        return {"status": "already_running"}

    agent_running_by_room[req.room_name] = True
    # Start agent in background safely
    asyncio.create_task(_start_agent(req.room_name))
    return {"status": "started"}

# ---- Background Agent Runner ----
async def _start_agent(room_name: str):
    try:
        # Lazy import inside task to avoid duplicate proto compilation
        from app.livekit_agent import run_agent_for_room
        await run_agent_for_room(room_name)
    finally:
        agent_running_by_room[room_name] = False

# ---- Transcript Functions ----
def add_transcript(room_name: str, role: str, text: str):
    if room_name not in transcripts_by_room:
        transcripts_by_room[room_name] = []
    
    transcript_entry = {
        "role": role,
        "text": text,
        "timestamp": time.time()
    }
    transcripts_by_room[room_name].append(transcript_entry)
    print(f"Added transcript to room '{room_name}': {role} - '{text}' (Total: {len(transcripts_by_room[room_name])})")

@app.get("/transcript")
def get_transcript(room: str):
    transcripts = transcripts_by_room.get(room, [])
    print(f"Transcript request for room '{room}': {len(transcripts)} transcripts found")
    if transcripts:
        print(f"Latest transcript: {transcripts[-1]}")
    return transcripts

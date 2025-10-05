from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    LIVEKIT_URL: str
    LIVEKIT_API_KEY: str
    LIVEKIT_API_SECRET: str

    SYSTEM_PROMPT: str = "You are a helpful assistant."

    OPENAI_API_KEY: str | None = None
    GROQ_API_KEY: str | None = None
    ELEVEN_API_KEY: str | None = None
    ELEVEN_VOICE_ID: str | None = None
    
    DEEPGRAM_API_KEY: str | None = None

    class Config:
        env_file = ".env"
        extra = "ignore"

@lru_cache
def get_settings() -> Settings:
    return Settings()
# src/event_library/config.py
import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    KAFKA_BOOTSTRAP_SERVERS: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    KAFKA_TOPIC_PREFIX: str = "events"

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
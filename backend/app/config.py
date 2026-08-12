from pydantic import BaseSettings


class Settings(BaseSettings):
    # Database settings
    database_url: str = "sqlite:///./test.db"
    database_echo: bool = False

    # Vector database settings
    vector_db_url: str = "http://localhost:8000"
    vector_db_api_key: str = "your_api_key"

    # Other settings can be added here
    ENABLE_QDRANT_MULTITENANCY_MODE: bool = True

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

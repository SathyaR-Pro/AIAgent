# config/settings.py
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM settings
    GEMINI_MODEL_NAME: str = "gemini-3.8-flash"
    GEMINI_API_KEY: Optional[str] = None

    # Database settings
    DATABASE_URL: str = "federal_register.db" 

    # Federal Register API settings
    FEDERAL_REGISTER_API_BASE_URL: str = "https://www.federalregister.gov/api/v1/documents.json"
    EXECUTIVE_ORDER_DOCUMENT_TYPE: str = "PRESDOCU" # Value used for API query

    # Logging level
    LOG_LEVEL: str = "INFO" # DEBUG, INFO, WARNING, ERROR, CRITICAL

settings = Settings()

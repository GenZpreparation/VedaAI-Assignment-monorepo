"""
Application configuration, loaded from environment variables (.env file supported).
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.6-flash"

    # Comma separated list of allowed origins for CORS (the Vite dev server by default)
    cors_origins: str = "http://localhost:5173"

    # Where uploaded files + rendered page images are stored
    data_dir: str = "./data"

    # Upload size guard (matches the "Max 10MB" hint shown in the frontend)
    max_upload_mb: int = 10

    # Rendering resolution for PDF -> image conversion
    pdf_render_dpi: int = 200

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


settings = Settings()

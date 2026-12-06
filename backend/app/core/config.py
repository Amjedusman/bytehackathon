from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "atlas-credentials.env", "../atlas-credentials.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "MediTrace API"
    env: str = "dev"
    debug: bool = True
    cors_origins: str = "http://localhost:5173"

    # MongoDB
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "meditrace"

    jwt_secret: str = "change-me-in-production-use-a-long-random-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30

    # DECLARE interview via opencode CLI agent configured by user
    opencode_bin: str = "opencode"
    declare_agent_name: str = "declare"
    # Separate agent for proposal extract/match/gap-fill (must NOT carry the DECLARE interview prompt)
    proposal_agent_name: str = "proposal"
    opencode_workdir: str = "."
    # Persistent opencode server (latency win: no process spawn per turn)
    opencode_server_url: str = "http://127.0.0.1:4096"

    # (legacy/direct Groq settings kept for reference; not used when using opencode CLI)
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    declare_model: str = "llama-3.3-70b-versatile"

    # Local vision model (mlx-vlm). Quantized 4-bit for 16GB Macs.
    vision_model: str = "mlx-community/Qwen3-VL-8B-Instruct-4bit"

    upload_dir: str = "uploads"
    max_upload_mb: int = 10

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir)
        if not path.is_absolute():
            path = Path.cwd() / path
        return path


settings = Settings()

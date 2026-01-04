from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    uploads_dir: str = "uploads"
    exports_dir: str = "exports"
    presets_dir: str = "presets"
    max_queue_size: int = 64
    worker_count: int = 4
    log_level: str = "INFO"


settings = Settings()



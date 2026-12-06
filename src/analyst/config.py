"""Settings, read from ANALYST_* environment variables or a local .env file.

Claude credentials are not part of the settings: the Anthropic SDK resolves them
itself, from an `ant auth login` profile or ANTHROPIC_API_KEY.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ANALYST_", env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    manifest_path: Path = Path("data/reports.yaml")
    generation_model: str = "claude-opus-5-5"
    embedding_model: str = "Snowflake/snowflake-arctic-embed-l-v2.0"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"

    @property
    def raw_dir(self) -> Path:
        """Downloaded report PDFs."""
        return self.data_dir / "raw"

    @property
    def parsed_dir(self) -> Path:
        """Extracted pages and transcribed tables."""
        return self.data_dir / "parsed"

    @property
    def index_dir(self) -> Path:
        """LanceDB tables: chunks, vectors and the full-text index."""
        return self.data_dir / "index"


@lru_cache
def get_settings() -> Settings:
    return Settings()

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://bolna:bolna_password@localhost:5432/bolna_calls"


settings = Settings()

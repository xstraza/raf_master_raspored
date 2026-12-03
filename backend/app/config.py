from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://raspored:raspored@localhost:5432/raspored"
    # Testovi prave i brišu ovu bazu, pa ne sme da bude ista kao database_url.
    test_database_url: str = "postgresql+psycopg://raspored:raspored@localhost:5432/raspored_test"


settings = Settings()

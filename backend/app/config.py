from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://raspored:raspored@localhost:5432/raspored"
    # Testovi prave i brišu ovu bazu, pa ne sme da bude ista kao database_url.
    test_database_url: str = "postgresql+psycopg://raspored:raspored@localhost:5432/raspored_test"

    # Najveće telo zahteva, u bajtovima. Najveći redovan zahtev je mreža dostupnosti, nekoliko kilobajta.
    max_request_bytes: int = 1_048_576
    # Najviše zahteva jednog klijenta za prikaz rasporeda u jednom prozoru.
    schedule_rate_limit: int = 120
    rate_limit_window_seconds: int = 60

    # Najviše pokretanja generisanja koja u isto vreme čekaju na radnika.
    generation_queue_limit: int = 20


settings = Settings()

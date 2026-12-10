"""Environment configuration. Nothing secret is hard-coded."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_file_encoding="utf-8")

    database_url: str = "postgresql+psycopg://gbpower:gbpower@localhost:5432/gbpower"
    elexon_base_url: str = "https://data.elexon.co.uk/bmrs/api/v1"
    octopus_base_url: str = "https://api.octopus.energy/v1"
    # "auto" asks /products/ for the current Agile import product.
    # Checked 4 Dec 2026: that product is still AGILE-24-10-01.
    agile_product_code: str = "auto"
    default_gsp: str = "C"
    rate_limit_per_minute: int = 60
    cors_origins: str = "http://localhost:5173"
    collect_carbon: bool = True
    carbon_base_url: str = "https://api.carbonintensity.org.uk"

    # Price alerts. "disabled" turns the sign-up off; "console" logs emails
    # instead of sending them (local development); "azure" sends through
    # Azure Communication Services.
    email_backend: str = "disabled"
    acs_connection_string: str = ""
    email_sender_address: str = ""
    # Signs unsubscribe links. Must be a long random secret in production.
    alert_secret: str = ""
    public_site_url: str = "http://localhost:5173"
    public_api_url: str = "http://localhost:8000"
    alert_subscribe_per_hour: int = 5

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

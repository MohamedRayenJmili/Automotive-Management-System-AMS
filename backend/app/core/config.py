from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://ams:ams@127.0.0.1:5432/ams"
    migration_database_url: str | None = None
    environment: str = "development"
    secret_key: str | None = None
    access_token_minutes: int = 30
    bootstrap_admin_username: str = "admin"
    bootstrap_admin_password: str | None = None
    bootstrap_organization_name: str = "AMS Organization"
    bootstrap_shop_name: str = "Main Shop"
    bootstrap_shop_code: str = "MAIN"

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        env_prefix="AMS_",
        extra="ignore",
    )

    @property
    def alembic_database_url(self) -> str:
        return self.migration_database_url or self.database_url


settings = Settings()

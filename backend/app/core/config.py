from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Database
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "traffic_sim"
    postgres_user: str = "traffic_user"
    postgres_password: str = "traffic_pass"

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379

    # Backend
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    debug: bool = True

    # SUMO
    sumo_home: str = "/usr/share/sumo"

    # Simulation
    sim_step_length: float = 0.1
    sim_default_speed: int = 10

    # UCSD Campus Bounds
    ucsd_north: float = 32.8866
    ucsd_south: float = 32.8678
    ucsd_east: float = -117.2220
    ucsd_west: float = -117.2456
    ucsd_center_lat: float = 32.8801
    ucsd_center_lon: float = -117.2340

    @property
    def database_url(self) -> str:
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def async_database_url(self) -> str:
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}"

    class Config:
        env_file = ".env"


@lru_cache
def get_settings() -> Settings:
    return Settings()

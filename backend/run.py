import uvicorn

from .config import get_settings


if __name__ == "__main__":
    settings = get_settings()
    settings.validate()
    uvicorn.run(
        "backend.main:app",
        host=settings.app_host,
        port=settings.app_port,
        log_level=settings.log_level.lower(),
    )

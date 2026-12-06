"""Cliente Redis singleton para o Atrator."""
import redis
from app.core.config import settings


def get_redis() -> redis.Redis:
    """Retorna uma instância singleton do cliente Redis.
    
    Returns:
        redis.Redis: Cliente Redis configurado com a URL do settings.
    """
    return redis.Redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_timeout=5,
        socket_connect_timeout=5,
    )
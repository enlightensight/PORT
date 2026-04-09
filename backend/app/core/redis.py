import redis.asyncio as redis

from app.config import settings

redis_client: redis.Redis = None


async def init_redis():
    global redis_client
    redis_client = redis.from_url(settings.redis_url, decode_responses=True)
    await redis_client.ping()


async def close_redis():
    global redis_client
    if redis_client:
        await redis_client.aclose()


def get_redis() -> redis.Redis:
    return redis_client

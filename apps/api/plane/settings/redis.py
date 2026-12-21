import redis
from django.conf import settings


def redis_instance():
    # connect to redis
    if settings.REDIS_SSL and settings.REDIS_URL and settings.REDIS_URL.startswith("rediss://"):
        # Use the same URL parsing for TLS credentials, database and query options.
        ri = redis.Redis.from_url(settings.REDIS_URL, db=0, **settings.REDIS_SSL_KWARGS)
    else:
        ri = redis.Redis.from_url(settings.REDIS_URL, db=0)

    return ri

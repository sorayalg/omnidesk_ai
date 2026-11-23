"""Approximate, session-aware presence with Redis-owned time and expiring keys."""
import logging
from functools import lru_cache

from django.conf import settings
from django.utils.crypto import salted_hmac
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry

logger = logging.getLogger(__name__)
DEVICE_TYPES = ("desktop", "mobile", "tablet", "unknown")

HEARTBEAT_SCRIPT = """
local clock = redis.call('TIME')
local now = tonumber(clock[1]) + tonumber(clock[2]) / 1000000
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
local kind = ARGV[3] or 'unknown'
if kind ~= 'desktop' and kind ~= 'mobile' and kind ~= 'tablet' then kind = 'unknown' end
-- Replace only this session, including pre-device entries. Other devices stay live.
redis.call('ZREM', KEYS[1], ARGV[1], ARGV[1] .. ':desktop',
    ARGV[1] .. ':mobile', ARGV[1] .. ':tablet', ARGV[1] .. ':unknown')
redis.call('ZADD', KEYS[1], now + tonumber(ARGV[2]), ARGV[1] .. ':' .. kind)
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[2]))
return 1
"""

ONLINE_SCRIPT = """
local clock = redis.call('TIME')
local now = tonumber(clock[1]) + tonumber(clock[2]) / 1000000
local sessions = redis.call('ZRANGEBYSCORE', KEYS[1], '(' .. tostring(now), '+inf')
local kinds = {}
for _, session in ipairs(sessions) do
    local kind = string.match(session, ':([a-z]+)$') or 'unknown'
    if kind ~= 'desktop' and kind ~= 'mobile' and kind ~= 'tablet' then kind = 'unknown' end
    kinds[kind] = true
end
local result = {}
for _, kind in ipairs({'desktop', 'mobile', 'tablet', 'unknown'}) do
    if kinds[kind] then table.insert(result, kind) end
end
return result
"""


@lru_cache(maxsize=4)
def _redis_client(url):
    return Redis.from_url(
        url, decode_responses=True, socket_connect_timeout=0.5, socket_timeout=0.5,
        retry=Retry(NoBackoff(), 0),
    )


def client():
    return _redis_client(settings.PRESENCE_REDIS_URL)


def presence_key(organization_id, user_id, version=0):
    key = f"{settings.PRESENCE_KEY_PREFIX}:{organization_id}:{user_id}"
    return f"{key}:v{version}" if version else key


def session_fingerprint(session_key):
    return salted_hmac("accounts.presence.session", session_key, algorithm="sha256").hexdigest()


def heartbeat(user, session_key, device="unknown"):
    if not session_key:
        return False
    try:
        client().eval(
            HEARTBEAT_SCRIPT, 1, presence_key(user.organization_id, user.pk, user.session_version),
            session_fingerprint(session_key), settings.PRESENCE_TIMEOUT,
            device if device in DEVICE_TYPES else "unknown",
        )
        return True
    except RedisError:
        logger.warning("Presence store unavailable during heartbeat.")
        return False


def end_session(user, session_key):
    if not session_key or not user.organization_id:
        return
    try:
        # Other devices have independent entries and remain online.
        fingerprint = session_fingerprint(session_key)
        client().zrem(
            presence_key(user.organization_id, user.pk, user.session_version), fingerprint,
            *(f"{fingerprint}:{kind}" for kind in DEVICE_TYPES),
        )
    except RedisError:
        # Redis outages must never prevent logging out. A stale entry expires.
        logger.warning("Presence store unavailable during logout.")


def clear_member_presence(organization_id, user_id, version):
    try:
        client().delete(presence_key(organization_id, user_id, version))
    except RedisError:
        logger.warning("Presence store unavailable during member revocation.")


def member_presence(organization_id, members):
    eligible = [user for user in members if user.is_active and user.email_verified_at is not None]
    result = {user.pk: {"presence": "offline", "devices": []} for user in members}
    if not eligible:
        return result
    try:
        pipeline = client().pipeline(transaction=False)
        for user in eligible:
            pipeline.eval(ONLINE_SCRIPT, 1, presence_key(organization_id, user.pk, user.session_version))
        for user, devices in zip(eligible, pipeline.execute()):
            result[user.pk] = {"presence": "online" if devices else "offline", "devices": devices}
    except RedisError:
        # An outage is unknown availability, not evidence that everyone is offline.
        result.update({user.pk: {"presence": "unknown", "devices": []} for user in eligible})
        logger.warning("Presence store unavailable while reading members.")
    return result

"""Coarse browser device hints; never use these labels for authorization."""


def device_type(user_agent):
    if not isinstance(user_agent, str) or len(user_agent) > 1024:
        return "unknown"
    agent = user_agent.lower()
    if not agent or any(token in agent for token in ("bot", "crawler", "spider", "curl/", "wget/", "python-requests")):
        return "unknown"
    if any(token in agent for token in ("ipad", "tablet", "kindle", "silk/")):
        return "tablet"
    if any(token in agent for token in ("iphone", "ipod", "windows phone", "mobile", "opera mini")):
        return "mobile"
    if "android" in agent:
        return "tablet"
    if "mozilla/" in agent and any(token in agent for token in ("windows nt", "macintosh", "x11", "cros")):
        return "desktop"
    return "unknown"

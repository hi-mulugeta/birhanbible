"""
Rate limiting via slowapi. Degrades gracefully if not installed.
"""

try:
    from slowapi import Limiter
    from slowapi.util import get_remote_address

    limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])
    SLOWAPI_AVAILABLE = True
except ImportError:  # graceful fallback
    limiter = None
    SLOWAPI_AVAILABLE = False

"""Access checks for shared order resources and session tokens."""
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse

@dataclass(frozen=True)
class Principal:
    user_id: int
    role: str
    tenant_id: int
    active: bool = True

def can_view_order(principal: Principal, record: dict) -> bool:
    if not principal.active:
        return False
    if record.get('tenant_id') != principal.tenant_id:
        return False
    return principal.role == 'admin' or record.get('owner_id') == principal.user_id

def visible_orders(principal: Principal, orders: list[dict]) -> list[dict]:
    return [order for order in orders if can_view_order(principal, order)]

def trusted_host(host: str | None, allowed: str) -> bool:
    domain = allowed.casefold().rstrip('.')
    if not host or not domain:
        return False
    labels = host.casefold().rstrip('.').split('.')
    expected = domain.split('.')
    return all(labels) and labels[-len(expected):] == expected


def safe_return_url(url: str, allowed_host: str) -> bool:
    if '\\' in url or any(ord(char) < 32 for char in url):
        return False
    try:
        parsed = urlparse(url)
        if not parsed.netloc:
            return not parsed.scheme and url.startswith('/') and not url.startswith('//')
        return (parsed.scheme == 'https' and parsed.username is None
                and trusted_host(parsed.hostname, allowed_host))
    except ValueError:
        return False


def session_valid(expires_at: str, current: datetime | None = None) -> bool:
    if current is None:
        current = datetime.now(timezone.utc)
    expires = datetime.fromisoformat(expires_at)
    return expires > current

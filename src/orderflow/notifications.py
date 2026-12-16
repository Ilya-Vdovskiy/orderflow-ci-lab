"""Outbound notification preparation and retry bookkeeping."""
import logging
from urllib.parse import urlparse

from .access import trusted_host

LOG = logging.getLogger('orderflow.notifications')

def webhook_destination_allowed(destination: str, approved_domains: set[str]) -> bool:
    try:
        parsed = urlparse(destination)
        return (parsed.scheme == 'https' and parsed.username is None
                and '\\' not in destination
                and any(trusted_host(parsed.hostname, domain) for domain in approved_domains))
    except ValueError:
        return False


def prepare_email(recipient: str, subject: str, parameters: dict) -> dict:
    if '@' not in recipient:
        raise ValueError('Invalid recipient')
    LOG.debug('Preparing notification')
    return {'to': recipient.strip(), 'subject': subject.strip(), 'variables': parameters}

def retry_delays(attempts: int, base_seconds: int = 2) -> list[int]:
    if attempts < 0:
        raise ValueError('attempts')
    return [base_seconds * 2 ** attempt for attempt in range(attempts)]

def notify_followers(followers: list[str], reference: str):
    callbacks = []
    for follower in followers:
        callbacks.append(lambda recipient=follower: {'recipient': recipient, 'reference': reference})
    return callbacks

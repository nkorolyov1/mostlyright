"""What is left out of everything that the guide publishes from its logs."""

from __future__ import annotations

import re

#: An account of a provider, as some providers name it in their error messages:
#: ``org_`` or ``org-`` and 20 or more letters and digits, as in a rate-limit
#: message that names the organisation whose limit was reached.
ACCOUNT_ID = re.compile(r"\borg[_-][0-9A-Za-z]{20,}")
#: What a published text holds in place of an account.
ACCOUNT_ID_REMOVED = "[account id removed]"


def without_accounts(text: str) -> str:
    """Return a text from a log with the accounts of providers left out."""
    return ACCOUNT_ID.sub(ACCOUNT_ID_REMOVED, text)

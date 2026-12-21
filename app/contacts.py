"""Helpers for platform-admin contact monitoring. No verification or auto-messaging."""
import re
from app.billing import whatsapp

# Additive upgrade for existing accounts; old rows intentionally stay blank.
USER_WHATSAPP_COLUMN_SQLITE = "ALTER TABLE users ADD COLUMN whatsapp VARCHAR(24) NOT NULL DEFAULT ''"
USER_WHATSAPP_COLUMN_POSTGRES = "ALTER TABLE users ADD COLUMN IF NOT EXISTS whatsapp VARCHAR(24) NOT NULL DEFAULT ''"

def contact_phone(value):
    """Canonical international number; blank/invalid legacy values are not linked."""
    try:
        return whatsapp(value)
    except ValueError:
        return ''

def wa_link(value):
    phone=contact_phone(value)
    return 'https://wa.me/'+phone[1:] if phone else ''

def contact_matches(query, name, email, company, phone):
    q=str(query or '').strip().casefold()
    if not q:
        return True
    if any(q in str(x or '').casefold() for x in (name,email,company,phone)):
        return True
    # Accept partial local and international phone searches, formatted or plain.
    if not re.fullmatch(r'[+0-9().\- ]+',q):
        return False
    digits=re.sub(r'\D','',q)
    if not digits:
        return False
    if digits.startswith('08'):
        digits='62'+digits[1:]
    normalized=contact_phone(phone)
    return bool(normalized and digits in normalized[1:])

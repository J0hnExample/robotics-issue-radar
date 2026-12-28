"""Conservative screening for public issue titles and labels, not anonymization."""
from html import unescape
import re
import unicodedata
from urllib.parse import unquote


_CONTACT = re.compile(
    r"@|\b(?:mailto|tel|sms)\s*:|[\[({]\s*at\s*[\])}]"
    r"|\bat\s+[\w-]+\s*(?:\.\s*[a-z]{2,}\b|(?:[\[({]\s*)?\bdot\b)"
    r"|\b(?:(?:first|last|full|user)[ _-]?name|name|user|owner|author|contact|"
    r"phone|mobile|e-?mail|anschrift|kontakt|telefon|handy|ansprechpartner)\s*[:=]\s*\S"
    r"|\b(?:my name is|mein name ist|reported by)\s+\w"
    r"|[/\\](?:users|home)[/\\]+[^/\\\s]|~[\w.-]+[/\\]"
)
_PHONE = re.compile(r"(?<![\w.#])\+?\(?\d(?:[ ()/.‐–-]{0,4}\d){6,14}(?!\w)")


def sensitive(text: str) -> bool:
    """Withhold the entire issue if its title or any label triggers this check."""
    value = unicodedata.normalize("NFKC", unescape(unquote(text))).casefold()
    if any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in value):
        return True
    if _CONTACT.search(value):
        return True

    for match in _PHONE.finditer(value):
        number = match.group()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", number):
            continue
        # Dotted versions and IPv4 addresses can resemble local numbers.
        if (re.fullmatch(r"\d+(?:\.\d+){2,}", number)
                and not re.fullmatch(r"\d{3}\.\d{3}\.\d{4}", number)):
            continue
        return True
    return False

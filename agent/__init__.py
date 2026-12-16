"""The logs of this repository are public. GitHub hides a secret there only when it appears whole, and
the errors of `requests` quote the address, which for Telegram and Gemini holds the secret. So every
such error is cleaned here, before any code can print it or cut it short."""
import os
import re


def redact(text) -> str:
    text = str(text)
    for name, value in os.environ.items():
        if len(value) >= 8 and re.search(r"TOKEN|KEY|SECRET", name):
            text = text.replace(value, "***")
    text = re.sub(r"bot\d+(:|%3A)[\w-]+", "bot***", text)
    return re.sub(r"([?&](?:key|token|access_token)=)[^&\s'\")]+", r"\1***", text)


def _clean_errors() -> None:
    try:
        from requests import RequestException, Response, Session
    except ImportError:
        return

    def wrap(call):
        def wrapped(*args, **kwargs):
            try:
                return call(*args, **kwargs)
            except RequestException as e:
                clean = type(e)(redact(e), request=e.request, response=e.response)
            raise clean from None  # without the original error, which a traceback would print too
        return wrapped

    if getattr(Session, "_redacted", False):
        return
    Session.request = wrap(Session.request)
    Response.raise_for_status = wrap(Response.raise_for_status)
    Session._redacted = True


_clean_errors()

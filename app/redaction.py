"""Secrets out of every log line (AGENTS.md rules 6 and 9).

Used by the log formatters (app/logging_setup.py) on every message and traceback, and by the
API's 500 handler (api/failsafe.py). It removes values, not whole lines: credentials in URLs,
bearer tokens, JWTs, Cookie and Authorization header values, presigned-URL signatures,
password/secret/token/api_key parameters, provider API keys, and the values of the process's
secret environment variables.
"""
import os
import re

_SECRET_NAME = re.compile(r"KEY|SECRET|PASSWORD|TOKEN|DSN|DATABASE_URL", re.IGNORECASE)
_URL_CREDENTIALS = re.compile(r"(?P<scheme>[a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@",
                              re.IGNORECASE)
_BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*")   # any JWT, header first
_HEADER = re.compile(r"((?:^|[\s'\"{,])(?:cookie|set-cookie|authorization|x-amz-security-token)"
                     r"['\"]?\s*[:=]\s*['\"]?)[^'\"\n]+", re.IGNORECASE)
_PRESIGNED = re.compile(r"((?:X-Amz-(?:Signature|Credential|Security-Token)|Signature|"
                        r"AWSAccessKeyId)=)[^&\s'\"]+", re.IGNORECASE)
_PARAM = re.compile(r"((?:password|passwd|secret|token|api[_-]?key|client_secret)"
                    r"['\"]?\s*[:=]\s*['\"]?)[^\s'\"&,}]+", re.IGNORECASE)
_API_KEY = re.compile(r"\b(?:AIza[0-9A-Za-z_-]{20,}|sk-ant-[A-Za-z0-9_-]{10,}|"
                      r"sk-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,})")


def redact(text: str) -> str:
    """`text` with every secret it can recognise replaced by ***."""
    for name, value in os.environ.items():
        if _SECRET_NAME.search(name) and len(value) >= 6:
            text = text.replace(value, "***")
    text = _URL_CREDENTIALS.sub(r"\g<scheme>***:***@", text)
    text = _BEARER.sub(r"\1***", text)
    text = _JWT.sub("***", text)
    text = _HEADER.sub(r"\1***", text)
    text = _PRESIGNED.sub(r"\1***", text)
    text = _PARAM.sub(r"\1***", text)
    return _API_KEY.sub("***", text)

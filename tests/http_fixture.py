"""In-memory publisher responses for download and browser tests."""
from email.message import Message
import io


def response(payload, content_type="application/octet-stream", *, status=200, **headers):
    result = io.BytesIO(payload)
    result.status = status
    result.headers = Message()
    result.headers["Content-Type"] = content_type
    for key, value in headers.items():
        result.headers[key.replace("_", "-")] = str(value)
    return result

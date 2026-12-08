"""Reading documents through the iLovePDF API (api.ilovepdf.com), the owner's own account.

Configuration (server only, never stored in the database, logged or returned by the API):
EZO_ILOVEPDF_PUBLIC_KEY and EZO_ILOVEPDF_SECRET_KEY, from the iLovePDF developer console.

Optimus never parses PDF/Office files in the API process (see documents/isolation.py). On a
host without Optimus's isolated document worker (Vercel), iLovePDF does that work on its own
servers instead: the file is sent to iLovePDF, and only the extracted plain text comes back
and is indexed as a normal text document. Each step uses the account's file credits.

Protocol (the same calls as iLovePDF's official SDKs):
  GET  https://api.ilovepdf.com/v1/start/{tool}  -> {"server", "task", remaining_*}
  POST https://{server}/v1/upload    (multipart: task, file) -> {"server_filename"}
  POST https://{server}/v1/process   (JSON: tool, task, files, options)
  GET  https://{server}/v1/download/{task} -> the output file (a ZIP for several outputs)
Every request carries a self-signed HS256 JWT ("jti" = public key) as a Bearer token.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import re
import time
import zipfile
from dataclasses import dataclass
from typing import Any

import httpx

START_URL = "https://api.ilovepdf.com"
TOKEN_SECONDS = 3600
# The worker server comes from iLovePDF's answer; only its own hosts may receive the file
# and the token.
_SERVER = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.ilovepdf\.com$")
MAX_OUTPUT_BYTES = 20_000_000
MAX_ZIP_MEMBERS = 200

OFFICE_EXTENSIONS = frozenset(
    {".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp"}
)
IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp"})
READABLE_EXTENSIONS = frozenset({".pdf", *OFFICE_EXTENSIONS, *IMAGE_EXTENSIONS})
OCR_LANGUAGES = ["uzb", "uzb_cyrl", "rus", "eng"]
MIN_TEXT_CHARS = 200
"""Less extracted text than this means a scan: run OCR, then extract again."""


class ILovePdfError(Exception):
    """`code` is one of: auth, quota, rate_limited, rejected, unavailable, timeout.
    `message` is safe to show; it never contains a key or document text."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class ReadResult:
    text: str
    steps: tuple[str, ...]
    """iLovePDF tools used, in order (each one used file credits)."""
    remaining_files: int | None
    pdf: bytes | None = None
    """For an Office file or image: the PDF iLovePDF made from it (its own layout, pages
    and tables; searchable text for images). None for an uploaded PDF."""


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def make_token(public_key: str, secret_key: str, now: int | None = None) -> str:
    """The self-signed JWT iLovePDF accepts (HS256, signed with the secret key)."""
    issued = int(time.time()) if now is None else now
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "iss": "",
        "aud": "",
        "iat": issued - 60,
        "nbf": issued - 60,
        "exp": issued + TOKEN_SECONDS,
        "jti": public_key,
    }
    signing_input = (
        f"{_b64(json.dumps(header, separators=(',', ':')).encode())}."
        f"{_b64(json.dumps(payload, separators=(',', ':')).encode())}"
    )
    signature = hmac.new(secret_key.encode(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{_b64(signature)}"


def kind_of(extension: str) -> str | None:
    ext = extension.lower()
    if ext == ".pdf":
        return "pdf"
    if ext in OFFICE_EXTENSIONS:
        return "office"
    if ext in IMAGE_EXTENSIONS:
        return "image"
    return None


class ILovePdfClient:
    def __init__(
        self,
        public_key: str,
        secret_key: str,
        *,
        start_url: str = START_URL,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 120.0,
    ) -> None:
        if not public_key or not secret_key:
            raise ValueError("iLovePDF public and secret keys are required")
        self._public = public_key
        self._secret = secret_key
        self._start = start_url.rstrip("/")
        self._transport = transport
        self._timeout = timeout
        self.remaining_files: int | None = None

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {make_token(self._public, self._secret)}"}

    async def _send(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=httpx.Timeout(self._timeout, connect=10.0),
                follow_redirects=False,
            ) as client:
                response = await client.request(method, url, headers=self._headers(), **kwargs)
        except httpx.TimeoutException:
            raise ILovePdfError("timeout", "iLovePDF did not answer in time.") from None
        except httpx.HTTPError:
            raise ILovePdfError("unavailable", "iLovePDF could not be reached.") from None
        if response.status_code < 400:
            return response
        raise _error_for(response)

    async def start(self, tool: str) -> tuple[str, str]:
        """A new task for `tool` on a worker server: (server base URL, task id)."""
        response = await self._send("GET", f"{self._start}/v1/start/{tool}")
        body = _json(response)
        server, task = body.get("server"), body.get("task")
        if not isinstance(server, str) or not _SERVER.match(server.lower()):
            raise ILovePdfError("unavailable", "iLovePDF returned an unexpected server.")
        if not isinstance(task, str) or not task:
            raise ILovePdfError("unavailable", "iLovePDF did not start the task.")
        remaining = body.get("remaining_files")
        self.remaining_files = remaining if isinstance(remaining, int) else None
        return f"https://{server.lower()}", task

    async def run(
        self, tool: str, filename: str, data: bytes, options: dict[str, Any] | None = None
    ) -> bytes:
        """One tool over one file; returns the output file's bytes."""
        server, task = await self.start(tool)
        upload = await self._send(
            "POST",
            f"{server}/v1/upload",
            data={"task": task},
            files={"file": (filename, data, "application/octet-stream")},
        )
        server_filename = _json(upload).get("server_filename")
        if not isinstance(server_filename, str) or not server_filename:
            raise ILovePdfError("unavailable", "iLovePDF did not accept the upload.")
        payload: dict[str, Any] = {
            "tool": tool,
            "task": task,
            "files": [{"server_filename": server_filename, "filename": filename}],
            **(options or {}),
        }
        await self._send("POST", f"{server}/v1/process", json=payload)
        download = await self._send("GET", f"{server}/v1/download/{task}")
        if len(download.content) > MAX_OUTPUT_BYTES:
            raise ILovePdfError("rejected", "iLovePDF's result is too large.")
        return download.content

    async def check(self) -> int | None:
        """Owner's key test: starts one task (no file is uploaded or processed)."""
        await self.start("extract")
        return self.remaining_files

    async def read_text(self, filename: str, data: bytes) -> ReadResult:
        """Plain text of a PDF, Office file or image (OCR for scans and photos)."""
        ext = "." + filename.lower().rpartition(".")[2] if "." in filename else ""
        kind = kind_of(ext)
        if kind is None:
            raise ILovePdfError("rejected", "iLovePDF cannot read this file type.")
        stem = filename.rsplit(".", 1)[0] or "document"
        steps: list[str] = []
        pdf = data
        if kind == "office":
            pdf = await self.run("officepdf", filename, data)
            steps.append("officepdf")
        elif kind == "image":
            pdf = await self.run("imagepdf", filename, data)
            steps.append("imagepdf")
        pdf_name = f"{stem}.pdf"
        if kind == "image":
            pdf = await self._ocr(pdf_name, pdf, steps)
        text = _text_of(await self.run("extract", pdf_name, pdf))
        steps.append("extract")
        if kind != "image" and len(text.strip()) < MIN_TEXT_CHARS:
            pdf = await self._ocr(pdf_name, pdf, steps)
            ocr_text = _text_of(await self.run("extract", pdf_name, pdf))
            steps.append("extract")
            if len(ocr_text.strip()) > len(text.strip()):
                text = ocr_text
        return ReadResult(
            text=text,
            steps=tuple(steps),
            remaining_files=self.remaining_files,
            pdf=pdf if kind != "pdf" else None,
        )

    async def _ocr(self, filename: str, pdf: bytes, steps: list[str]) -> bytes:
        result = await self.run("pdfocr", filename, pdf, {"ocr_languages": OCR_LANGUAGES})
        steps.append("pdfocr")
        return result


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise ILovePdfError("unavailable", "iLovePDF returned an unexpected answer.")
    return body


def _error_for(response: httpx.Response) -> ILovePdfError:
    status = response.status_code
    try:
        body = response.json()
    except ValueError:
        body = None
    detail = ""
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            detail = str(error.get("message") or error.get("type") or "")
        else:
            detail = str(body.get("message") or body.get("name") or "")
    lowered = detail.lower()
    if status == 429:
        return ILovePdfError("rate_limited", "iLovePDF is busy (too many requests). Try later.")
    if any(word in lowered for word in ("credit", "quota", "remaining files", "not enough")):
        return ILovePdfError("quota", "The iLovePDF account has no file credits left.")
    if status in (401, 403):
        return ILovePdfError("auth", "iLovePDF rejected the API keys.")
    if status >= 500:
        return ILovePdfError("unavailable", f"iLovePDF had an error (HTTP {status}).")
    return ILovePdfError("rejected", f"iLovePDF could not process the file (HTTP {status}).")


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("cp1251", errors="replace")


def _text_of(output: bytes) -> str:
    """extract returns a .txt file; several outputs come as a ZIP of .txt files."""
    if output[:4] != b"PK\x03\x04":
        return _decode(output)
    parts: list[str] = []
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(output)) as archive:
            members = [i for i in archive.infolist() if i.filename.lower().endswith(".txt")]
            for info in sorted(members, key=lambda i: i.filename)[:MAX_ZIP_MEMBERS]:
                total += info.file_size
                if total > MAX_OUTPUT_BYTES:
                    raise ILovePdfError("rejected", "iLovePDF's result is too large.")
                parts.append(_decode(archive.read(info)))
    except zipfile.BadZipFile:
        raise ILovePdfError("unavailable", "iLovePDF returned a damaged result.") from None
    return "\n\n".join(parts)


def client_from_settings(settings: Any) -> ILovePdfClient | None:
    """The configured client, or None when either key is missing."""
    public = getattr(settings, "ilovepdf_public_key", None)
    secret = getattr(settings, "ilovepdf_secret_key", None)
    if public is None or secret is None:
        return None
    public_value, secret_value = public.get_secret_value(), secret.get_secret_value()
    if not public_value.strip() or not secret_value.strip():
        return None
    return ILovePdfClient(public_value.strip(), secret_value.strip())

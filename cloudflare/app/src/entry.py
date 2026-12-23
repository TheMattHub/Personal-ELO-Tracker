"""Runs the Flask app inside a Cloudflare Durable Object.

The Durable Object holds the database, so app and data sit in the same place and
queries are plain function calls. ``cloudflare/front`` receives the visitors and
passes everything except static files to this object.
"""

import hashlib
from io import BytesIO
from urllib.parse import unquote_to_bytes, urlsplit

import js
from pyodide.ffi import to_js
from workers import DurableObject, Response, WorkerEntrypoint

from elo_club import create_app
from elo_club.storage import DurableObjectStorage


class RollBack(Exception):
    """Leaves the transaction without saving."""


def install_scrypt() -> None:
    """Python on Workers has no OpenSSL. Password hashing uses the runtime's own scrypt."""
    if hasattr(hashlib, "scrypt"):
        return
    crypto = js.process.getBuiltinModule("node:crypto")

    def scrypt(password, *, salt, n, r, p, maxmem=0, dklen=64):
        options = js.Object.new()
        options.N, options.r, options.p, options.maxmem = n, r, p, maxmem or 64 * 1024 * 1024
        arguments = js.Array.of(None, to_js(password), to_js(salt), dklen, options)
        call = js.Reflect.apply(js.Function.prototype.bind, crypto.scryptSync, arguments)
        # Pyodide cannot convert the Buffer that scryptSync returns, so the call and the
        # copy into a plain Uint8Array both happen on the JavaScript side.
        length_one = js.Object.new()
        length_one.length = 1
        digests = js.Reflect.apply(js.Array.from_, js.Array, js.Array.of(length_one, call))
        return js.Reflect.construct(js.Uint8Array, digests).to_bytes()

    hashlib.scrypt = scrypt


def wsgi_environ(method: str, url: str, headers: list, body: bytes) -> dict:
    parts = urlsplit(url)
    environ = {
        "REQUEST_METHOD": method,
        "SCRIPT_NAME": "",
        "PATH_INFO": unquote_to_bytes(parts.path).decode("latin-1"),
        "QUERY_STRING": parts.query,
        "SERVER_NAME": parts.hostname,
        "SERVER_PORT": str(parts.port or (443 if parts.scheme == "https" else 80)),
        "SERVER_PROTOCOL": "HTTP/1.1",
        "HTTP_HOST": parts.netloc,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.version": (1, 0),
        "wsgi.url_scheme": parts.scheme,
        "wsgi.input": BytesIO(body),
        "wsgi.errors": js_console,
        "wsgi.multithread": False,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
    }
    for name, value in headers:
        key = name.upper().replace("-", "_")
        if key == "CONTENT_TYPE":
            environ[key] = value
        elif key not in {"HOST", "CONTENT_LENGTH"}:
            environ[f"HTTP_{key}"] = value
    return environ


class js_console:
    """``wsgi.errors`` stream that ends up in the Worker's logs."""

    @staticmethod
    def write(text: str) -> None:
        if text.strip():
            js.console.error(text.rstrip())

    @staticmethod
    def flush() -> None:
        pass


def call_app(app, environ: dict) -> tuple[int, list, bytes]:
    started = {}

    def start_response(status, headers, exc_info=None):
        started["status"], started["headers"] = int(status.split(" ", 1)[0]), headers

    chunks = app(environ, start_response)
    try:
        body = b"".join(chunks)
    finally:
        if hasattr(chunks, "close"):
            chunks.close()
    return started["status"], started["headers"], body


def js_response(status: int, headers: list, body: bytes):
    js_headers = js.Headers.new()
    for name, value in headers:
        js_headers.append(name, value)
    init = js.Object.new()
    init.status, init.headers = status, js_headers
    content = None if status in {204, 304} else to_js(body)
    return js.Response.new(content, init) if content is not None else js.Response.new(js.undefined, init)


class Club(DurableObject):
    def __init__(self, ctx, env):
        super().__init__(ctx, env)
        self.app = None
        # The Workers SDK wraps storage and converts every value both ways, which turns
        # NULL and column lists into something else. Use the JavaScript object itself.
        self.js_storage = getattr(ctx.storage, "_binding", ctx.storage)
        self.storage = DurableObjectStorage(self.js_storage.sql)

    def build_app(self):
        install_scrypt()
        public_url = getattr(self.env, "PUBLIC_URL", None) or ""
        return create_app(
            {
                "HOSTED": True,
                "STORAGE": self.storage,
                "PUBLIC_URL": public_url,
                "SETUP_CODE": getattr(self.env, "SETUP_CODE", None) or "",
                "OPEN_REGISTRATION": False,
                "DEMO": getattr(self.env, "DEMO", None) == "1",
            }
        )

    async def fetch(self, request):
        request = getattr(request, "js_object", request)
        body = (await request.arrayBuffer()).to_bytes()
        headers = [(entry[0], entry[1]) for entry in js.Array.from_(request.headers.entries())]
        environ = wsgi_environ(request.method, request.url, headers, body)
        result = None

        def handle():
            nonlocal result
            if self.app is None:
                self.app = self.build_app()
            self.storage.uncommitted = False
            result = call_app(self.app, environ)
            if result[0] >= 500 or self.storage.uncommitted:
                raise RollBack

        try:
            self.js_storage.transactionSync(handle)
        except Exception:
            # The transaction is rolled back. If there is a page to show, show it.
            if result is None:
                raise
        return js_response(*result)


class Default(WorkerEntrypoint):
    """Not reachable from outside: only ``cloudflare/front`` talks to the ``Club`` object."""

    async def fetch(self, request):
        return Response("Not found", status=404)

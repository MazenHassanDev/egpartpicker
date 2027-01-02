"""Stands in for the bucket that holds backups, so that none leave the computer."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import unquote, urlsplit


@contextmanager
def running_bucket():
    """Yields its files by name, and the environment variables that lead to it."""
    files = {}

    class Bucket(BaseHTTPRequestHandler):
        @property
        def name(self):
            return unquote(urlsplit(self.path).path).removeprefix("/backups").strip("/")

        def do_PUT(self):
            files[self.name] = self.rfile.read(int(self.headers["Content-Length"]))
            self.answer(200)

        def do_DELETE(self):
            files.pop(self.name, None)
            self.answer(204)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            if not self.name:
                listed = "".join(f"<Contents><Key>{name}</Key></Contents>" for name in files)
                self.answer(200, f"<ListBucketResult>{listed}</ListBucketResult>".encode())
            elif self.name in files:
                self.answer(200, files[self.name])
            else:
                self.answer(404)

        def answer(self, status, body=b""):
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("ETag", '"unchanged"')
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def log_message(self, *arguments):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Bucket) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        yield (
            files,
            {
                "R2_ENDPOINT": f"http://127.0.0.1:{server.server_port}",
                "R2_BUCKET": "backups",
                "R2_ACCESS_KEY_ID": "test",
                "R2_SECRET_ACCESS_KEY": "test",
            },
        )
        server.shutdown()

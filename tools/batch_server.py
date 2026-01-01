import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


def batch(index, size):
    return [index * size + offset for offset in range(1, size + 1)]


def main():
    parser = argparse.ArgumentParser(
        description="Serve a dataset in batches. The last batch is held back until --release-delay "
        "seconds after the first request for a path; each path is its own dataset."
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=9000)
    parser.add_argument("--batches", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--release-delay", type=float, default=2700, help="seconds, default 2700 (45 minutes)")
    args = parser.parse_args()
    first_request = {}
    last = args.batches - 1

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            try:
                cursor = int(parse_qs(url.query).get("cursor", ["0"])[0])
            except ValueError:
                self.reply(400, {"error": "invalid cursor"})
                return
            started = first_request.setdefault(url.path, time.monotonic())
            if cursor > last:
                self.reply(200, {"done": True})
            elif cursor == last and time.monotonic() < started + args.release_delay:
                self.reply(200, {"pending": True})
            else:
                self.reply(200, {"items": batch(cursor, args.batch_size), "next": cursor + 1})

        def reply(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    total = sum(sum(batch(index, args.batch_size)) for index in range(args.batches))
    print(
        f"serving {args.batches} batches of {args.batch_size} on port {args.port}, "
        f"expected total {total} and count {args.batches * args.batch_size}, "
        f"last batch released {args.release_delay:g}s after the first request for a path",
        flush=True,
    )
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()

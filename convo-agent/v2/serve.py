"""Serve the v2 page on http://localhost:8720:  python -m v2.serve [--port 8720]

The page in web/ is static. This server adds one thing: /config.js, built from the repo's .env, so the
gateway URL and key are neither committed nor typed into the browser. It has no API of its own: the page
calls the Orkes API Gateway directly.

The port matters when the gateway's CORS setting allows one origin (http://localhost:8720); `*` allows any.
"""
import argparse
import functools
import http.server
import json
import os

from common.orkes import ui_url

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def config():
    ui = ui_url()  # also loads .env
    return {"gatewayUrl": os.environ["CONVO_GATEWAY_URL"],
            "gatewayKey": os.environ["CONVO_GATEWAY_KEY"],
            "uiUrl": ui}


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        if self.path != "/config.js":
            self.send_header("Cache-Control", "no-cache")  # browsers recheck, so an updated page is never stale
        super().end_headers()

    def do_GET(self):
        if self.path != "/config.js":
            return super().do_GET()
        body = ("window.CONVO = %s;\n" % json.dumps(config())).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/javascript")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def server(port):
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=WEB))


def main():
    ap = argparse.ArgumentParser(description="serve the v2 page")
    ap.add_argument("--port", type=int, default=8720)
    port = ap.parse_args().port
    print("v2 page: http://localhost:%d/   (Ctrl+C to stop)" % port)
    try:
        server(port).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

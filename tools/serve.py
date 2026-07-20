#!/usr/bin/env python3
"""
serve.py -- Development server for the love.js build.

Serves the build directory with:
  - correct MIME types for WebAssembly (.wasm -> application/wasm, required
    for WebAssembly.instantiateStreaming) and Emscripten binary bundles
    (.data/.mem -> application/octet-stream)
  - CORS headers on every response (Access-Control-Allow-Origin: *)
  - COOP/COEP headers so a future pthread (SharedArrayBuffer) build works
  - Cache-Control: no-store so iterated builds are never stale

Usage:
  python tools/serve.py [directory] [--port N]      (defaults: web-build, 8000)
Then open http://localhost:8000/
"""

import argparse
import http.server
import mimetypes
import os
import socketserver

# Explicit registrations -- Windows registry-based MIME detection gets
# .wasm wrong (or missing) on many machines, which silently kills
# instantiateStreaming and falls back to slow ArrayBuffer compilation.
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("application/octet-stream", ".data")
mimetypes.add_type("application/octet-stream", ".mem")
mimetypes.add_type("application/octet-stream", ".symbols")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("audio/ogg", ".ogg")


class LoveJSHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        # Cross-origin isolation: required only if you later build LÖVE with
        # -s USE_PTHREADS=1 (SharedArrayBuffer). Harmless for this build.
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def log_message(self, fmt, *args):
        # Keep the useful line, drop the noise.
        if args and isinstance(args[1], str) and args[1].startswith("404"):
            super().log_message(fmt, *args)
        elif args and "200" in str(args[1:]):
            pass  # comment out to silence everything


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", nargs="?", default="web-build")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    os.chdir(args.directory)
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("", args.port), LoveJSHandler) as httpd:
        print("Serving '%s' at http://localhost:%d/  (Ctrl+C to stop)"
              % (os.getcwd(), args.port))
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

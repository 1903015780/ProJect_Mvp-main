#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

FRONTEND_ROOT = Path(__file__).resolve().parent
DIST_DIR = FRONTEND_ROOT / "dist"

if str(FRONTEND_ROOT) not in sys.path:
    sys.path.insert(0, str(FRONTEND_ROOT))

from tools import asset_map_api, indicator_api, master_data_api, points_api, quality_api
from tools.json_safe import dumps_json


class MasterDataRuntimeHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, directory: str | None = None, api_only: bool = False, **kwargs):
        self.api_only = api_only
        super().__init__(*args, directory=directory, **kwargs)

    def do_GET(self) -> None:
        self._dispatch_request("GET")

    def do_POST(self) -> None:
        self._dispatch_request("POST")

    def _dispatch_request(self, method: str) -> None:
        parsed = urlparse(self.path)
        if (
            parsed.path.startswith("/api/asset-map/")
            or parsed.path.startswith("/api/master-data/")
            or parsed.path.startswith("/api/points/")
            or parsed.path.startswith("/api/quality/")
            or parsed.path.startswith("/api/indicators/")
        ):
            self._handle_api(parsed, method)
            return
        if method == "GET" and parsed.path == "/healthz":
            self._write_json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "api": True,
                    "apiOnly": self.api_only,
                    "distReady": (DIST_DIR / "index.html").exists(),
                },
            )
            return
        if method != "GET":
            self.send_error(HTTPStatus.METHOD_NOT_ALLOWED, "Unsupported method for this path.")
            return
        if self.api_only:
            self.send_error(HTTPStatus.NOT_FOUND, "This runtime server is running in api-only mode.")
            return
        self._serve_spa(parsed.path)

    def _handle_api(self, parsed, method: str) -> None:
        query = {key: values[-1] for key, values in parse_qs(parsed.query, keep_blank_values=True).items()}
        if parsed.path == "/api/asset-map/overview" and method == "GET":
            status, payload = asset_map_api.api_response("overview", query)
        elif parsed.path == "/api/master-data/overview" and method == "GET":
            status, payload = master_data_api.api_response("overview", {})
        elif parsed.path == "/api/master-data/entity" and method == "GET":
            status, payload = master_data_api.api_response("entity", query)
        elif parsed.path == "/api/points/overview" and method == "GET":
            status, payload = points_api.api_response("overview", {})
        elif parsed.path == "/api/points/detail" and method == "GET":
            status, payload = points_api.api_response("detail", query)
        elif parsed.path == "/api/quality/overview" and method == "GET":
            status, payload = quality_api.api_response("overview", {})
        elif parsed.path == "/api/quality/task-detail" and method == "GET":
            status, payload = quality_api.api_response("task-detail", query)
        elif parsed.path == "/api/quality/batch-detail" and method == "GET":
            status, payload = quality_api.api_response("batch-detail", query)
        elif parsed.path == "/api/indicators/overview" and method == "GET":
            status, payload = indicator_api.api_response("overview", query)
        elif parsed.path == "/api/indicators/detail" and method == "GET":
            status, payload = indicator_api.api_response("detail", query)
        elif parsed.path == "/api/indicators/execution-detail" and method == "GET":
            status, payload = indicator_api.api_response("execution-detail", query)
        elif parsed.path == "/api/indicators/demo-run" and method == "POST":
            status, payload = indicator_api.api_response("demo-run", query)
        else:
            status, payload = HTTPStatus.NOT_FOUND, {"message": f"Unknown API path: {parsed.path}"}
        self._write_json(status, payload)

    def _serve_spa(self, route_path: str) -> None:
        index_file = DIST_DIR / "index.html"
        if not index_file.exists():
            self.send_error(
                HTTPStatus.SERVICE_UNAVAILABLE,
                "front-end/dist is missing. Run `cd front-end && npm run build` first.",
            )
            return

        requested = Path(route_path.lstrip("/"))
        if route_path == "/" or not requested.suffix:
            self.path = "/index.html"
        else:
            translated = Path(self.translate_path(route_path))
            if not translated.exists():
                self.send_error(HTTPStatus.NOT_FOUND, f"Static asset not found: {route_path}")
                return
        super().do_GET()

    def _write_json(self, status: int | HTTPStatus, payload: object) -> None:
        body = dumps_json(payload).encode("utf-8")
        self.send_response(int(status))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def make_handler(*, directory: Path | str | None = None, api_only: bool = False):
    runtime_directory = str(directory or DIST_DIR)
    return partial(MasterDataRuntimeHandler, directory=runtime_directory, api_only=api_only)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the built front-end and DuckDB-backed runtime APIs.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument(
        "--api-only",
        action="store_true",
        help="Only expose /api/asset-map/*, /api/master-data/*, /api/points/*, /api/quality/*, /api/indicators/* and /healthz.",
    )
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), make_handler(api_only=args.api_only))
    mode = "api-only" if args.api_only else "full runtime"
    print(f"Data foundation runtime server listening on http://{args.host}:{args.port} ({mode})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

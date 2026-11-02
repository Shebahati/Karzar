"""Isolated nginx+mock API harness for freeze controller tests."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import textwrap
import time
from pathlib import Path

from scripts.ops import nginx_batch01_freeze_lib as lib

_HARNESS_BACKEND = textwrap.dedent(
    """
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import json

    class H(BaseHTTPRequestHandler):
        def _json(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            if self.path == "/ready":
                self._json(200, {"ready": True})
                return
            if self.path.startswith("/static/"):
                self._json(200, {"static": True})
                return
            self._json(200, {"upstream": True, "method": "GET", "path": self.path})
        def do_HEAD(self):
            self.send_response(200); self.end_headers()
        def do_OPTIONS(self):
            self.send_response(204); self.end_headers()
        def do_POST(self):
            if "/products/" in self.path and "/images" in self.path:
                self._json(401, {"detail": "Not authenticated"})
                return
            if self.path.startswith("/api/v1/checkout") or "/payments/" in self.path:
                self._json(201, {"ok": True})
                return
            self._json(200, {"upstream": True, "method": "POST", "path": self.path})
        def do_PATCH(self):
            if "/images" in self.path:
                self._json(401, {"detail": "Not authenticated"})
                return
            self._json(200, {"upstream": True})
        def do_DELETE(self):
            if "/images" in self.path:
                self._json(401, {"detail": "Not authenticated"})
                return
            self.send_response(204); self.end_headers()
        def do_PUT(self):
            if "/images" in self.path:
                self._json(401, {"detail": "Not authenticated"})
                return
            self._json(200, {"upstream": True})
        def log_message(self, *args): pass

    HTTPServer(("127.0.0.1", 0), H).serve_forever()
    """
)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class IsolatedFreezeHarness:
    def __init__(self, tmp_path: Path, *, symlink_site: bool = False) -> None:
        self.root = tmp_path / "nginx_root"
        self.symlink_site = symlink_site
        self.backend_port = _free_port()
        self.nginx_port = _free_port()
        self.backend_proc: subprocess.Popen[bytes] | None = None
        self._write_tree()

    @property
    def api_base(self) -> str:
        return f"http://127.0.0.1:{self.nginx_port}"

    def _write_tree(self) -> None:
        etc = self.root / "etc/nginx"
        snippets = etc / "snippets"
        confd = etc / "conf.d"
        sites = etc / "sites-enabled"
        logs = self.root / "logs"
        sbin = self.root / "sbin"
        for path in (snippets, confd, sites, logs, sbin):
            path.mkdir(parents=True, exist_ok=True)

        (self.root / "tmp").mkdir(exist_ok=True)
        (lib.PathLayout(root=self.root).sessions_root()).mkdir(parents=True, exist_ok=True)

        nginx_bin = shutil.which("nginx") or "/usr/sbin/nginx"
        if Path(nginx_bin).exists():
            shutil.copy2(nginx_bin, sbin / "nginx")

        maps_placeholder = etc / "conf.d" / "placeholder.conf"
        maps_placeholder.write_text("# empty\n", encoding="utf-8")

        site_body = textwrap.dedent(
            f"""
            upstream karzar_api {{
                server 127.0.0.1:{self.backend_port};
            }}
            server {{
                listen {self.nginx_port};
                server_name api.karzartools.com;
                access_log logs/access.log;
                include snippets/karzar-batch01-freeze-if.conf;
                location / {{
                    proxy_pass http://karzar_api;
                    proxy_http_version 1.1;
                    proxy_set_header Connection "";
                }}
            }}
            """
        ).strip() + "\n"

        if self.symlink_site:
            available_dir = etc / "sites-available"
            available_dir.mkdir(parents=True, exist_ok=True)
            available = available_dir / "karzar"
            available.write_text(site_body, encoding="utf-8")
            sites_karzar = sites / "karzar"
            sites_karzar.symlink_to(os.path.relpath(available, sites))
        else:
            sites_karzar = sites / "karzar"
            sites_karzar.write_text(site_body, encoding="utf-8")

        nginx_conf = etc / "nginx.conf"
        nginx_conf.write_text(
            textwrap.dedent(
                """
                worker_processes 1;
                pid logs/nginx.pid;
                error_log logs/error.log;
                events { worker_connections 128; }
                http {
                    include conf.d/*.conf;
                    include sites-enabled/*;
                }
                """
            ).strip()
            + "\n",
            encoding="utf-8",
        )

        # Inactive snippet/maps until controller activates.
        lib.atomic_write_regular_file(
            lib.PathLayout(root=self.root).server_snippet(),
            lib.render_server_if_snippet(generation_id="test", active=False),
        )

    def start(self) -> None:
        backend_script = self.root / "backend.py"
        backend_script.write_text(
            _HARNESS_BACKEND.replace("127.0.0.1", "127.0.0.1").replace(
                "HTTPServer((\"127.0.0.1\", 0)",
                f"HTTPServer((\"127.0.0.1\", {self.backend_port})",
            ),
            encoding="utf-8",
        )
        self.backend_proc = subprocess.Popen(
            [sys.executable, str(backend_script)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.3)
        layout = lib.PathLayout(root=self.root)
        ok, out = lib.nginx_test(layout)
        if not ok:
            raise RuntimeError(f"nginx -t failed: {out}")
        subprocess.run(
            [str(layout.nginx_binary()), "-p", str(self.root), "-c", str(layout.nginx_conf())],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.2)

    def reload(self) -> None:
        layout = lib.PathLayout(root=self.root)
        subprocess.run(
            [
                str(layout.nginx_binary()),
                "-s",
                "reload",
                "-p",
                str(self.root),
                "-c",
                str(layout.nginx_conf()),
            ],
            check=True,
        )
        time.sleep(0.2)

    def stop(self) -> None:
        layout = lib.PathLayout(root=self.root)
        subprocess.run(
            [str(layout.nginx_binary()), "-s", "stop", "-p", str(self.root)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if self.backend_proc:
            self.backend_proc.terminate()
            self.backend_proc.wait(timeout=3)

    def env(self) -> dict[str, str]:
        return {lib.ISOLATED_ROOT_ENV: str(self.root)}

#!/usr/bin/env python3
"""MCP mouse server for Linux.

The MCP tools are deterministic: they only move or click when an agent calls
them. They use xdotool for the real desktop cursor and expose a local HTTP
bridge for a GitHub Pages web client.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class MouseController:
    def __init__(self) -> None:
        self.x = 0
        self.y = 0
        self.screen_width = 0
        self.screen_height = 0
        self.running = True
        self.lock = threading.Lock()
        self._refresh_screen_size()

    def _run(self, *args: str) -> None:
        subprocess.run(["xdotool", *args], check=True)

    def _refresh_screen_size(self) -> None:
        try:
            size = subprocess.check_output(
                ["xdotool", "getdisplaygeometry"], text=True
            ).strip().split()
            if len(size) == 2:
                self.screen_width, self.screen_height = map(int, size)
            else:
                self.screen_width, self.screen_height = 1920, 1080
        except (FileNotFoundError, subprocess.CalledProcessError, ValueError):
            self.screen_width, self.screen_height = 1920, 1080

    def status(self) -> dict[str, Any]:
        with self.lock:
            try:
                position = subprocess.check_output(
                    ["xdotool", "getmouselocation", "--shell"], text=True
                )
                values = dict(
                    line.split("=", 1)
                    for line in position.strip().splitlines()
                    if "=" in line
                )
                self.x = int(values.get("X", self.x))
                self.y = int(values.get("Y", self.y))
            except (FileNotFoundError, subprocess.CalledProcessError):
                pass
            return {
                "running": self.running,
                "position": {"x": self.x, "y": self.y},
                "screen": {
                    "width": self.screen_width,
                    "height": self.screen_height,
                },
            }

    def move_to(self, x: float, y: float) -> dict[str, Any]:
        x = max(0, min(self.screen_width - 1, int(x)))
        y = max(0, min(self.screen_height - 1, int(y)))
        with self.lock:
            self._run("mousemove", "--sync", str(x), str(y))
            self.x, self.y = x, y
        return self.status()

    def move_relative(self, dx: float, dy: float) -> dict[str, Any]:
        with self.lock:
            self._run("mousemove_relative", "--sync", str(int(dx)), str(int(dy)))
        return self.status()

    def click(self, button: int) -> dict[str, Any]:
        if button not in (1, 2, 3):
            raise ValueError("button must be 1 (LMB), 2 (RMB), or 3 (middle)")
        with self.lock:
            self._run("click", str(button))
        return self.status()

    def double_click(self, button: int = 1) -> dict[str, Any]:
        if button not in (1, 2, 3):
            raise ValueError("button must be 1 (LMB), 2 (RMB), or 3 (middle)")
        with self.lock:
            self._run("click", "--repeat", "2", "--delay", "70", str(button))
        return self.status()

    def scroll(self, direction: str, amount: int = 3) -> dict[str, Any]:
        direction = direction.lower()
        if direction not in ("up", "down", "left", "right"):
            raise ValueError("direction must be up, down, left, or right")
        amount = max(1, min(100, int(amount)))
        button = {"up": 4, "down": 5, "left": 6, "right": 7}[direction]
        with self.lock:
            self._run("click", "--repeat", str(amount), str(button))
        return self.status()


class McpServer:
    def __init__(self, mouse: MouseController) -> None:
        self.mouse = mouse

    @staticmethod
    def result(request_id: Any, result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def error(request_id: Any, code: int, message: str) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        }

    def tools(self) -> list[dict[str, Any]]:
        position_schema = {
            "type": "object",
            "properties": {
                "x": {"type": "number"},
                "y": {"type": "number"},
            },
            "required": ["x", "y"],
        }
        return [
            {"name": "mouse_status", "description": "Read cursor position and screen size.",
             "inputSchema": {"type": "object", "properties": {}}},
            {"name": "mouse_move_to", "description": "Move the real cursor to absolute coordinates.",
             "inputSchema": position_schema},
            {"name": "mouse_move_relative", "description": "Move the real cursor by a relative offset.",
             "inputSchema": position_schema},
            {"name": "mouse_lmb", "description": "Click the left mouse button once.",
             "inputSchema": {"type": "object", "properties": {}}},
            {"name": "mouse_rmb", "description": "Click the right mouse button once.",
             "inputSchema": {"type": "object", "properties": {}}},
            {"name": "mouse_middle", "description": "Click the middle mouse button once.",
             "inputSchema": {"type": "object", "properties": {}}},
            {"name": "mouse_double_click", "description": "Double-click a mouse button.",
             "inputSchema": {"type": "object", "properties": {
                 "button": {"type": "integer", "enum": [1, 2, 3], "default": 1}
             }}},
            {"name": "mouse_scroll", "description": "Scroll up, down, left, or right.",
             "inputSchema": {"type": "object", "properties": {
                 "direction": {"type": "string", "enum": ["up", "down", "left", "right"]},
                 "amount": {"type": "integer", "minimum": 1, "maximum": 100, "default": 3},
             }, "required": ["direction"]}},
        ]

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "mouse_status":
            return self.mouse.status()
        if name == "mouse_move_to":
            return self.mouse.move_to(float(arguments["x"]), float(arguments["y"]))
        if name == "mouse_move_relative":
            return self.mouse.move_relative(float(arguments["x"]), float(arguments["y"]))
        if name == "mouse_lmb":
            return self.mouse.click(1)
        if name == "mouse_rmb":
            return self.mouse.click(3)
        if name == "mouse_middle":
            return self.mouse.click(2)
        if name == "mouse_double_click":
            return self.mouse.double_click(int(arguments.get("button", 1)))
        if name == "mouse_scroll":
            return self.mouse.scroll(arguments["direction"], int(arguments.get("amount", 3)))
        raise ValueError(f"Unknown tool: {name}")

    def handle(self, request: dict[str, Any]) -> dict[str, Any] | None:
        request_id = request.get("id")
        method = request.get("method")
        if method == "initialize":
            return self.result(request_id, {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "secondary-mouse", "version": "2.0.0"},
                "capabilities": {"tools": {}},
            })
        if method == "ping":
            return self.result(request_id, {})
        if method == "notifications/initialized":
            return None
        if method == "tools/list":
            return self.result(request_id, {"tools": self.tools()})
        if method == "tools/call":
            params = request.get("params", {})
            result = self.call_tool(params.get("name", ""), params.get("arguments", {}))
            return self.result(request_id, {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]
            })
        if request_id is not None:
            return self.error(request_id, -32601, "Method not found")
        return None

    def serve(self) -> None:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
                response = self.handle(request)
                if response is not None:
                    print(json.dumps(response, ensure_ascii=False), flush=True)
            except json.JSONDecodeError:
                print(json.dumps(self.error(None, -32700, "Parse error")), flush=True)
            except (ValueError, KeyError, subprocess.CalledProcessError) as exc:
                print(json.dumps(self.error(
                    request.get("id") if "request" in locals() else None,
                    -32602,
                    str(exc),
                )), flush=True)


class BridgeHandler(BaseHTTPRequestHandler):
    server: "MouseBridgeServer"

    def _json(self, status: int, value: dict[str, Any]) -> None:
        body = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self._json(204, {})

    def do_GET(self) -> None:
        if self.path == "/status":
            self._json(200, self.server.mouse.status())
        else:
            self._json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length) or b"{}")
            mcp = McpServer(self.server.mouse)
            result = mcp.call_tool(body.get("tool", ""), body.get("arguments", {}))
            self._json(200, result)
        except (json.JSONDecodeError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
            self._json(400, {"error": str(exc)})

    def log_message(self, format: str, *args: Any) -> None:
        return


class MouseBridgeServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], mouse: MouseController) -> None:
        super().__init__(address, BridgeHandler)
        self.mouse = mouse


def main() -> int:
    mouse = MouseController()
    if "--bridge" in sys.argv:
        server = MouseBridgeServer(("127.0.0.1", 8765), mouse)
        threading.Thread(target=server.serve_forever, daemon=True).start()

    McpServer(mouse).serve()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

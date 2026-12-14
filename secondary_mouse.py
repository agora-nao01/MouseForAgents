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
import tkinter as tk
from typing import Any


class MouseController:
    def __init__(self) -> None:
        self.x = 0
        self.y = 0
        self.screen_width = 0
        self.screen_height = 0
        self.running = True
        self.lock = threading.Lock()
        self.overlay: DesktopOverlay | None = None
        self.overlay_x = 200
        self.overlay_y = 200
        self._refresh_screen_size()

    def _run(self, *args: str) -> None:
        subprocess.run(["xdotool", *args], check=True, timeout=0.5)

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
                    ["xdotool", "getmouselocation", "--shell"],
                    text=True,
                    timeout=0.25,
                )
                values = dict(
                    line.split("=", 1)
                    for line in position.strip().splitlines()
                    if "=" in line
                )
                self.x = int(values.get("X", self.x))
                self.y = int(values.get("Y", self.y))
            except (
                FileNotFoundError,
                subprocess.CalledProcessError,
                subprocess.TimeoutExpired,
            ):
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
            self.overlay_x, self.overlay_y = x, y
        self._show_overlay(x, y)
        return self.status()

    def move_relative(self, dx: float, dy: float) -> dict[str, Any]:
        with self.lock:
            self._run("mousemove_relative", "--sync", str(int(dx)), str(int(dy)))
            self.overlay_x = max(
                0, min(self.screen_width - 38, self.overlay_x + int(dx))
            )
            self.overlay_y = max(
                0, min(self.screen_height - 48, self.overlay_y + int(dy))
            )
        self._show_overlay(self.overlay_x, self.overlay_y)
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

    def set_overlay(self, overlay: "DesktopOverlay") -> None:
        self.overlay = overlay

    def _show_overlay(self, x: int, y: int) -> None:
        if self.overlay is not None:
            self.overlay.move(x, y)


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


class DesktopOverlay:
    def __init__(self, mouse: MouseController) -> None:
        self.mouse = mouse
        self.root = tk.Tk()
        self.root.title("Copilot Secondary Mouse")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.geometry("38x48+0+0")

        transparent = "#010203"
        self.root.configure(bg=transparent)
        try:
            self.root.attributes("-transparentcolor", transparent)
        except tk.TclError:
            pass

        self.canvas = tk.Canvas(
            self.root, width=38, height=48, highlightthickness=0,
            bg=transparent, bd=0,
        )
        self.canvas.pack()
        self.pointer = self.canvas.create_polygon(
            5, 3, 5, 38, 14, 30, 21, 44, 27, 41,
            20, 27, 32, 27, fill="#53b9ff", outline="white", width=2,
        )
        self.status = self.canvas.create_text(
            19, 47, text="COPILOT", fill="#53b9ff",
            font=("TkDefaultFont", 7), anchor="n",
        )
        mouse.set_overlay(self)
        self.move(mouse.overlay_x, mouse.overlay_y)

    def move(self, x: int, y: int) -> None:
        try:
            self.root.after_idle(
                lambda: self.root.geometry(
                    f"+{max(0, min(self.mouse.screen_width - 38, x))}"
                    f"+{max(0, min(self.mouse.screen_height - 48, y))}"
                )
            )
        except tk.TclError:
            pass

    def run(self) -> None:
        self.root.mainloop()


def mouse_width() -> int:
    try:
        size = subprocess.check_output(
            ["xdotool", "getdisplaygeometry"], text=True, timeout=0.25
        ).strip().split()
        return int(size[0]) if len(size) == 2 else 1920
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return 1920


def mouse_height() -> int:
    try:
        size = subprocess.check_output(
            ["xdotool", "getdisplaygeometry"], text=True, timeout=0.25
        ).strip().split()
        return int(size[1]) if len(size) == 2 else 1080
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return 1080


def main() -> int:
    mouse = MouseController()
    if "--headless" not in sys.argv:
        try:
            overlay = DesktopOverlay(mouse)
            threading.Thread(target=McpServer(mouse).serve, daemon=True).start()
            overlay.run()
        except tk.TclError as exc:
            print(f"Desktop unavailable: {exc}", file=sys.stderr)
            McpServer(mouse).serve()
    else:
        McpServer(mouse).serve()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

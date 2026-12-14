import unittest
from unittest.mock import patch

from secondary_mouse import McpServer, MouseController


class MouseControllerTests(unittest.TestCase):
    @patch("secondary_mouse.subprocess.run")
    @patch.object(MouseController, "_cursor_position", return_value=(400, 300))
    def test_click_at_restores_user_cursor(self, cursor_position, run) -> None:
        mouse = MouseController()
        mouse.click_at(900, 600, 1)
        calls = [call.args[0] for call in run.call_args_list]
        self.assertIn(["xdotool", "mousemove", "--sync", "900", "600"], calls)
        self.assertIn(["xdotool", "click", "1"], calls)
        self.assertIn(["xdotool", "mousemove", "--sync", "400", "300"], calls)

    def test_overlay_stays_independent_of_real_cursor_status(self) -> None:
        mouse = MouseController()
        mouse.overlay_x = 300
        mouse.overlay_y = 400
        mouse.x = 900
        mouse.y = 700
        self.assertEqual((mouse.overlay_x, mouse.overlay_y), (300, 400))

    @patch("secondary_mouse.subprocess.run")
    def test_left_click_uses_button_one(self, run) -> None:
        mouse = MouseController()
        mouse.click(1)
        run.assert_any_call(["xdotool", "click", "1"], check=True, timeout=0.5)

    @patch("secondary_mouse.subprocess.run")
    def test_right_click_uses_button_three(self, run) -> None:
        mouse = MouseController()
        mouse.click(3)
        run.assert_any_call(["xdotool", "click", "3"], check=True, timeout=0.5)

    @patch("secondary_mouse.subprocess.run")
    def test_scroll_down_repeats_wheel_button(self, run) -> None:
        mouse = MouseController()
        mouse.scroll("down", 4)
        run.assert_any_call(
            ["xdotool", "click", "--repeat", "4", "5"],
            check=True,
            timeout=0.5,
        )

    def test_invalid_button_is_rejected(self) -> None:
        mouse = MouseController()
        with self.assertRaises(ValueError):
            mouse.click(99)


class McpServerTests(unittest.TestCase):
    def test_mcp_lists_mouse_tools(self) -> None:
        mouse = MouseController()
        names = {tool["name"] for tool in McpServer(mouse).tools()}
        self.assertIn("mouse_lmb", names)
        self.assertIn("mouse_rmb", names)
        self.assertIn("mouse_scroll", names)


if __name__ == "__main__":
    unittest.main()

"""Tests for demo."""
import unittest
from unittest import mock

from penntech import demo as demo_mod


class DemoTests(unittest.TestCase):
    def test_offline_demo_runs(self):
        with mock.patch("builtins.print"):
            demo_mod.demo()


if __name__ == "__main__":
    unittest.main()

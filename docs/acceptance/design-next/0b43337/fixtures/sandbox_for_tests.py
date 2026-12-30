"""Require the Chromium sandbox for every launch in the retained browser suite."""
from playwright.sync_api import BrowserType


def require_sandbox(launch):
    def checked(self, *args, **kwargs):
        assert kwargs.get("chromium_sandbox", True)
        assert not any(arg == "--no-sandbox" for arg in (kwargs.get("args") or []))
        kwargs["chromium_sandbox"] = True
        return launch(self, *args, **kwargs)
    return checked


def pytest_configure():
    BrowserType.launch = require_sandbox(BrowserType.launch)
    BrowserType.launch_persistent_context = require_sandbox(BrowserType.launch_persistent_context)

"""تليجرام: شخصي منفصل عن قنوات البوت، بلا أكواد/توكنز في الردود."""
import os
import sys
import tempfile

os.environ["HOME"] = tempfile.mkdtemp(prefix="sc-telegram-")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "electron", "sidecar"))
sys.path.insert(0, os.path.dirname(__file__))

import telegram_bot  # noqa: E402
from providers import store  # noqa: E402


def main():
    store.set_workspace("shared", legacy=True)
    store.save_snapshot({"activeProfile": "shared"})
    st = telegram_bot.status()
    assert st["personal"]["kind"] == "personal" and st["personal"]["automatic"] is False
    assert st["bot"]["kind"] == "bot" and st["bot"]["status"] == "setup_required"
    st = telegram_bot.set_personal_status({"status": "linked"})
    assert st["personal"]["status"] == "linked" and st["bot"]["status"] == "setup_required"
    assert telegram_bot.set_personal_status({"status": "code123"})["ok"] is False
    saved = telegram_bot.save({"token": "BOT-TOKEN-SECRET", "chat": "@channel"})
    assert saved["bot"]["status"] == "configured" and saved["chat"] == "@channel"
    assert "BOT-TOKEN-SECRET" not in str(saved)
    cleared = telegram_bot.clear_personal()
    assert cleared["personal"]["status"] == "disconnected"
    assert cleared["bot"]["status"] == "configured"  # فصل الشخصي لا يفصل البوت
    print("telegram_test: PASS")


if __name__ == "__main__":
    main()

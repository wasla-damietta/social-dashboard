"""اختبارات ماسنجر: فصل الشخصي عن الصفحة + بوابة موافقة الإرسال."""
import os
import sys
import tempfile

os.environ["HOME"] = tempfile.mkdtemp(prefix="sc-messenger-")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "electron", "sidecar"))
sys.path.insert(0, os.path.dirname(__file__))

import messenger_api  # noqa: E402
import secure  # noqa: E402
from providers import store  # noqa: E402


def main():
    store.set_workspace("shared", legacy=True)
    store.save_snapshot({"activeProfile": "shared"})
    st = messenger_api.status()
    assert st["personal"]["kind"] == "personal" and st["personal"]["automatic"] is False
    assert st["page"]["kind"] == "page" and st["page"]["status"] == "setup_required"
    assert "token" not in str(st).lower() or "hasToken" in str(st)

    st = messenger_api.set_personal_status({"status": "linked"})
    assert st["personal"]["status"] == "linked"
    assert st["page"]["status"] == "setup_required"  # الشخصي لا يهيئ الصفحة
    assert messenger_api.set_personal_status({"status": "bogus"})["ok"] is False
    cleared = messenger_api.clear_personal()
    assert cleared["personal"]["status"] == "disconnected"
    assert cleared["clearBrowserSession"] is True

    # إرسال الصفحة من غير موافقة يقف بمعاينة، ولا يتصل بميتا
    blocked = messenger_api.send({"recipientId": "123", "message": "أهلاً"})
    assert blocked["ok"] is False and blocked["needsApproval"] is True
    assert blocked["preview"]["message"] == "أهلاً"
    bad_tag = messenger_api.send({"recipientId": "1", "message": "x",
                                  "approved": True, "tag": "PROMO"})
    assert bad_tag["ok"] is False

    # تهيئة صفحة بتوكن مشفر: الحالة configured من غير كشف التوكن
    store.save_snapshot({
        "activeProfile": "shared",
        "publishers": {"facebook": secure.seal_account(
            {"token": "PAGE-TOKEN-SECRET", "page": "999", "page_name": "صفحتي"})},
    })
    st = messenger_api.status()
    assert st["page"]["status"] == "configured" and st["page"]["pageId"] == "999"
    assert "PAGE-TOKEN-SECRET" not in str(st)
    print("messenger_test: PASS")


if __name__ == "__main__":
    main()

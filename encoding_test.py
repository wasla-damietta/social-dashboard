"""اختبار الترميز: عربي في الطلب، ومفتاح فيه عربي مايكسرش التطبيق بخطأ codec غامض."""
import json
import sys
import threading
import http.server
import socketserver

sys.path.insert(0, ".")

import main as app


class Fake(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        size = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(size)
        text = raw.decode("utf-8")
        Fake.seen.append({"key": self.headers.get("x-goog-api-key"),
                          "body": json.loads(text), "raw": raw})
        reply = {"candidates": [{"content": {"parts": [{"text": "أهلاً يا محمد، أنا شغال بالعربي"}]}}]}
        out = json.dumps(reply, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def serve():
    srv = socketserver.TCPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def main():
    srv, port = serve()
    app.GEMINI_URL = f"http://127.0.0.1:{port}/v1beta/models/gemini-flash-latest:generateContent"
    arabic_prompt = "السلام عليكم، اقترح ٣ منشورات الأسبوع ده"

    reply = app.ai_request("AIzaSyTESTKEY1234567890", "أنت مساعد عربي", arabic_prompt, "gemini")
    assert reply.startswith("أهلاً"), reply
    sent = Fake.seen[-1]
    assert sent["key"] == "AIzaSyTESTKEY1234567890", sent["key"]
    assert "السلام عليكم" in json.dumps(sent["body"], ensure_ascii=False)
    assert b"\\u" not in sent["raw"], "الطلب اتبعت بتهريب unicode بدل UTF-8"

    # مفتاح ملزوق معاه كلام عربي: بنستخرج المفتاح بدل ما الطلب يفشل
    messy = "مفتاح Gemini: AIzaSyTESTKEY1234567890"
    assert app.ai_request(messy, "s", "اختبار", "gemini").startswith("أهلاً")

    # مفتاح عربي بالكامل: رسالة مفهومة، مش UnicodeEncodeError
    try:
        app.ai_request("مفتاح", "s", "اختبار", "gemini")
        raise AssertionError("كان المفروض يفشل")
    except ValueError as error:
        text = str(error)
        assert "المفتاح" in text, text
        assert "codec" not in text.lower(), text

    # providers المباشرين كمان
    from providers.gemini import Gemini
    from providers.base import ProviderError, api_key
    assert api_key("sk-abc-123456789012345") == "sk-abc-123456789012345"
    try:
        api_key("مفتاح عربي")
        raise AssertionError("كان المفروض يفشل")
    except ProviderError as error:
        assert "المفتاح" in str(error), error
    # مفتاح Gemini شكله غلط: رسالة بتقول الشكل الصح
    from providers.base import clean_key
    _key, _problem = clean_key("AIza123", "gemini")
    assert "AIza" in _problem and "٣٩" in _problem, _problem

    print("encoding test ok")
    srv.shutdown()


if __name__ == "__main__":
    main()

"""إضافات وصفية: ملف JSON يصف طلب نشر واحد، دون تنفيذ أي كود."""
import hashlib
import ipaddress
import json
import re
from urllib.parse import urlparse

from .base import Plugin, PublishError, post_json, q

NAME = re.compile(r"^[a-z][a-z0-9_]{0,23}$")
HOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")
HEADER = re.compile(r"^[A-Za-z0-9-]{1,40}$")
MAX_SIZE = 6000

TEMPLATE = {
    "name": "موقعي",
    "kind": "api",
    "limit": 500,
    "help": "اشرح هنا كيف تحصل على الرمز.",
    "fields": [{"name": "token", "label": "رمز الوصول", "secret": True}],
    "request": {
        "url": "https://example.com/api/posts",
        "headers": {"authorization": "Bearer {token}"},
        "body": {"content": "{text}"},
    },
}


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)
    elif value is not None and not isinstance(value, (int, float, bool)):
        raise PublishError("نوع بيانات غير مدعوم في الإضافة")


def _host(url, what):
    parts = urlparse(url)
    if parts.scheme != "https" or not parts.hostname:
        raise PublishError(f"{what} يجب أن يبدأ بـ https://")
    if "{" in parts.netloc or parts.username or parts.password:
        raise PublishError("اسم الموقع لا يقبل متغيرات أو بيانات دخول")
    host = parts.hostname.lower()
    try:
        ipaddress.ip_address(host)
        numeric = True
    except ValueError:
        numeric = False
    if numeric:
        raise PublishError("العناوين الرقمية غير مسموحة، استخدم اسم موقع")
    if host == "localhost" or "." not in host or host.endswith((".local", ".internal")):
        raise PublishError("اسم الموقع غير مسموح (محلي أو غير عام)")
    return host


def parse_spec(raw):
    """يتحقق من النص ويعيد وصفاً سليماً، أو يرفع PublishError."""
    if len(raw or "") > MAX_SIZE:
        raise PublishError("الملف كبير جداً")
    try:
        spec = json.loads(raw)
    except (TypeError, ValueError):
        raise PublishError("النص ليس JSON صحيحاً")
    if not isinstance(spec, dict):
        raise PublishError("يجب أن يكون الملف كائن JSON")
    name = spec.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
        raise PublishError("الاسم مطلوب (حتى 40 حرفاً)")
    kind = spec.get("kind", "api")
    if kind not in ("api", "share"):
        raise PublishError("النوع إما api أو share")
    limit = spec.get("limit", 0)
    if not isinstance(limit, int) or isinstance(limit, bool) or not 0 <= limit <= 100000:
        raise PublishError("الحد الأقصى للحروف غير صحيح")
    if not isinstance(spec.get("help", ""), str) or len(spec.get("help", "")) > 300:
        raise PublishError("الوصف طويل")
    fields = spec.get("fields", [])
    if not isinstance(fields, list) or len(fields) > 6:
        raise PublishError("الحقول: حتى 6")
    names = []
    for field in fields:
        if not isinstance(field, dict) or not NAME.match(str(field.get("name", ""))) \
                or field["name"] == "text":
            raise PublishError("اسم الحقل: حروف إنجليزية صغيرة وأرقام و _ ولا يكون text")
        if not isinstance(field.get("label", ""), str) or len(field.get("label", "")) > 80:
            raise PublishError("وصف الحقل طويل")
        names.append(field["name"])
    if len(set(names)) != len(names):
        raise PublishError("أسماء الحقول مكررة")
    allowed = set(names) | {"text"}
    if kind == "share":
        url = spec.get("share_url")
        if not isinstance(url, str):
            raise PublishError("share_url مطلوب")
        _host(url, "share_url")
        used = set(HOLDER.findall(url))
        if "text" not in used or not used <= {"text"}:
            raise PublishError("share_url يحتوي {text} فقط")
        if fields:
            raise PublishError("إضافة الفتح لا تحتاج حقولاً")
    else:
        request = spec.get("request")
        if not isinstance(request, dict) or not isinstance(request.get("url"), str):
            raise PublishError("request.url مطلوب")
        _host(request["url"], "عنوان الإرسال")
        headers = request.get("headers", {})
        body = request.get("body")
        if not isinstance(headers, dict) or len(headers) > 8 or not all(
                HEADER.match(str(k)) and isinstance(v, str) for k, v in headers.items()):
            raise PublishError("الترويسات غير صحيحة (حتى 8)")
        if not isinstance(body, dict):
            raise PublishError("request.body مطلوب ككائن JSON")
        used = set()
        for part in (request["url"], headers, body):
            for text in _strings(part):
                used |= set(HOLDER.findall(text))
        if "text" not in used:
            raise PublishError("يجب أن يحتوي الطلب على {text}")
        if not used <= allowed:
            raise PublishError("متغيرات غير معرّفة: " + "، ".join(sorted(used - allowed)))
    return spec


def plugin_key(spec):
    digest = hashlib.sha1(json.dumps(spec, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return "custom_" + digest[:8]


def _fill(value, values, quote=False):
    if isinstance(value, str):
        return HOLDER.sub(lambda m: (q(values[m.group(1)]) if quote else values[m.group(1)])
                          if m.group(1) in values else m.group(0), value)
    if isinstance(value, dict):
        return {_fill(k, values): _fill(v, values) for k, v in value.items()}
    if isinstance(value, list):
        return [_fill(v, values) for v in value]
    return value


class JsonPlugin(Plugin):
    def __init__(self, spec):
        self.spec = spec
        self.key = plugin_key(spec)
        self.name = spec["name"].strip()
        self.kind = spec.get("kind", "api")
        self.limit = spec.get("limit", 0)
        self.help = spec.get("help", "") or "إضافة خارجية."
        self.fields = [(f["name"], f.get("label") or f["name"], bool(f.get("secret")))
                       for f in spec.get("fields", [])]

    def publish(self, creds, text, media=""):
        self.check(text)
        values = {**{n: (creds or {}).get(n, "") for n, _, _ in self.fields}, "text": text}
        request = self.spec["request"]
        post_json(_fill(request["url"], values, quote=True),
                  _fill(request["body"], values), _fill(request.get("headers", {}), values))
        return f"نُشر على {self.name}"

    def share_url(self, text):
        return _fill(self.spec["share_url"], {"text": text}, quote=True)


def describe(spec):
    """سطور تُعرض للمستخدم قبل الموافقة: إلى أين يذهب نصه ورموزه."""
    lines = []
    if spec.get("kind", "api") == "share":
        lines.append("الجهة: " + urlparse(spec["share_url"]).hostname)
        lines.append("يفتح صفحة النشر عندها ونصك في الرابط، وتضغط أنت «نشر».")
        return lines
    request = spec["request"]
    lines.append("الجهة: " + urlparse(request["url"]).hostname)
    lines.append("يُرسل إليها نص المنشور عند النشر.")
    for field in spec.get("fields", []):
        mark = "{" + field["name"] + "}"
        where = [label for label, part in (("العنوان", request["url"]),
                                           ("الترويسات", request.get("headers", {})),
                                           ("المحتوى", request.get("body", {})))
                 if mark in " ".join(_strings(part))]
        lines.append(f"حقل «{field.get('label') or field['name']}» يُرسل في: "
                     + ("، ".join(where) or "لا يُستخدم"))
    return lines

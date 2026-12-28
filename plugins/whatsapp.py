from .base import Plugin, q


class WhatsApp(Plugin):
    key, name, kind, limit = "whatsapp", "واتساب", "share", 0
    icon, auth = "✆", "share"
    help = ("واتساب الشخصي يدوي فقط: افتح WhatsApp Web الرسمي داخل التطبيق "
            "وأكّد الربط من هاتفك عبر QR أو كود إقران؛ رقم الهاتف وحده لا يكفي. "
            "رابط المشاركة يجهز النص وتضغط أنت إرسال بعد المعاينة والموافقة، "
            "ولا يوجد إرسال جماعي أو أتمتة غير رسمية. WhatsApp Business Cloud API "
            "إعداد أعمال منفصل تمامًا.")

    def share_url(self, text):
        return "https://wa.me/?text={}".format(q(text))

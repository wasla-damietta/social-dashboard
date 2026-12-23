"""كتالوج المزوّدين: نص/صور/فيديو/صوت — بادج، سطر تعريفي، ومكان المفتاح.

كل مزوّد هنا ليه: مفتاح داخلي، الاسم، النوع، البادج (مجاني/مفتاح/مدفوع)،
سطر عربي واحد، ورابط صفحة المفاتيح. النداء الفعلي بيتضاف في طبقة المزوّد.
"""

FREE, KEY, PAID = "مجاني", "مفتاح", "مدفوع"

TEXT = "نص"
IMAGE = "صور"
VIDEO = "فيديو"
AUDIO = "صوت"

# (المفتاح، الاسم، النوع، البادج، سطر عربي، صفحة المفاتيح)
CATALOG = [
    ("groq", "Groq", TEXT, FREE, "أسرع ردود نصية، خطة مجانية بحد يومي",
     "console.groq.com/keys"),
    ("openrouter", "OpenRouter", TEXT, FREE, "بوابة واحدة لموديلات كتير، وفيه موديلات مجانية",
     "openrouter.ai/keys"),
    ("mistral", "Mistral", TEXT, KEY, "موديلات نصية أوروبية، خطة تجريبية مجانية",
     "console.mistral.ai"),
    ("deepseek", "DeepSeek", TEXT, PAID, "نص رخيص وجودة عالية، بيفهم العربي",
     "platform.deepseek.com"),
    ("anthropic", "Claude (Anthropic)", TEXT, PAID, "نص طويل ودقيق، كل طلب بخصم من الرصيد",
     "console.anthropic.com/settings/keys"),
    ("xai", "xAI Grok", TEXT, PAID, "موديل نصي من xAI، محتاج رصيد",
     "console.x.ai"),
    ("cerebras", "Cerebras", TEXT, FREE, "ردود سريعة جداً، خطة مجانية للمطورين",
     "cloud.cerebras.ai"),
    ("cloudflare", "Cloudflare Workers AI", TEXT, FREE, "موديلات مجانية بحد يومي على حساب Cloudflare",
     "dash.cloudflare.com"),
    ("huggingface", "Hugging Face", TEXT, FREE, "آلاف الموديلات المجانية بمفتاح واحد",
     "huggingface.co/settings/tokens"),

    ("bfl", "Black Forest Labs (Flux)", IMAGE, PAID, "أقوى موديلات Flux للصور الواقعية",
     "api.bfl.ai"),
    ("ideogram", "Ideogram", IMAGE, PAID, "صور فيها نصوص مكتوبة صح",
     "ideogram.ai/api"),
    ("recraft", "Recraft", IMAGE, PAID, "صور وأيقونات وستايلات تصميم",
     "recraft.ai"),
    ("stability", "Stability AI", IMAGE, PAID, "Stable Diffusion برصيد مدفوع",
     "platform.stability.ai"),
    ("fal", "Fal.ai", IMAGE, PAID, "بوابة سريعة لموديلات صور وفيديو",
     "fal.ai/dashboard/keys"),
    ("replicate", "Replicate", IMAGE, PAID, "تشغيل أي موديل مفتوح بمفتاح واحد",
     "replicate.com/account/api-tokens"),
    ("leonardo", "Leonardo", IMAGE, PAID, "صور بستايلات جاهزة وتحكم دقيق",
     "leonardo.ai"),
    ("pollinations", "Pollinations", IMAGE, FREE, "صور بلا مفتاح (بحد 768 بكسل)، ومفتاح يفتح كل المقاسات",
     "enter.pollinations.ai"),

    ("veo", "Veo (عبر Gemini)", VIDEO, KEY, "فيديو من نص بمفتاح Gemini",
     "aistudio.google.com/apikey"),
    ("runway", "Runway", VIDEO, PAID, "فيديو سينمائي من نص أو صورة",
     "dev.runwayml.com"),
    ("luma", "Luma", VIDEO, PAID, "فيديو ناعم بحركة كاميرا واقعية",
     "lumalabs.ai/api"),
    ("kling", "Kling", VIDEO, PAID, "فيديو طويل نسبياً وحركة كويسة",
     "klingai.com"),
    ("hailuo", "Hailuo", VIDEO, PAID, "فيديو سريع للريلز",
     "hailuoai.video"),
    ("pika", "Pika", VIDEO, PAID, "تأثيرات وفيديو قصير للترند",
     "pika.art"),
    ("seedance", "Seedance", VIDEO, PAID, "فيديو من صورة بحركة ثابتة",
     "volcengine.com"),

    ("elevenlabs", "ElevenLabs", AUDIO, PAID, "أفضل صوت بشري متعدد اللغات",
     "elevenlabs.io/app/settings/api-keys"),
    ("speechgen", "SpeechGen", AUDIO, KEY, "أصوات عربية طبيعية بأسعار صغيرة",
     "speechgen.io"),
    ("deepgram", "Deepgram", AUDIO, PAID, "تفريغ صوت ونص من الفيديو بسرعة",
     "console.deepgram.com"),
    ("assemblyai", "AssemblyAI", AUDIO, PAID, "تفريغ صوت عربي وإنجليزي بدقة",
     "assemblyai.com/dashboard"),
    ("playht", "PlayHT", AUDIO, PAID, "أصوات عربية وإنجليزية للتسجيل",
     "play.ht"),
]

BY_KEY = {item[0]: item for item in CATALOG}


def of(kind):
    """كل مزوّدي نوع واحد (نص/صور/فيديو/صوت)."""
    return [item for item in CATALOG if item[2] == kind]


def groups():
    """{النوع: [المزوّدين]} — للعرض في تبويبات شاشة المزوّدين."""
    out = {}
    for item in CATALOG:
        out.setdefault(item[2], []).append(item)
    return out


def badge_colors(badge):
    """لون البادج: مجاني أخضر، مفتاح سماوي، مدفوع برتقالي."""
    return {FREE: "#22E58A", KEY: "#19D3FF", PAID: "#FFB020"}.get(badge, "#9AA6D8")

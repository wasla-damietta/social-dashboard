"""تجميع المزوّدين لشاشة المزوّدين: OAuth / مجاني / مفتاح API / متوافق مع OpenAI.

الأسماء هنا مأخوذة من شاشة المستخدم المرجعية، وكل اسم اتأكدنا إنه مزوّد حقيقي
وليه موقع رسمي. العلامة (mark) حروف أولى بلون المزوّد — مش شعار مرسوم.
"""

OAUTH, FREE, KEY, COMPATIBLE = "oauth", "free", "key", "compatible"

# (المفتاح، الاسم، الحروف، اللون، الموقع، نوع الربط)
GROUPS = [
    ("OAuth Providers", OAUTH, [
        ("claude_code", "Claude Code", "CC", "#D97757", "https://www.anthropic.com/claude-code"),
        ("antigravity", "Antigravity", "AG", "#4285F4", "https://antigravity.google/"),
        ("openai_codex", "OpenAI Codex", "OC", "#10A37F", "https://openai.com/codex/"),
        ("github_copilot", "GitHub Copilot", "GH", "#6E7681", "https://github.com/features/copilot"),
        ("cursor_ide", "Cursor IDE", "CU", "#7C3AED", "https://cursor.com/"),
        ("kilo_code", "Kilo Code", "KC", "#F2B01E", "https://kilo.ai/"),
        ("cline", "Cline", "CL", "#22C55E", "https://cline.bot/"),
    ]),
    ("Free Providers", FREE, [
        ("iflow", "iFlow AI", "IF", "#2E7BFF", "https://platform.iflow.cn/en/"),
        ("qwen_code", "Qwen Code", "QW", "#8B2CF5", "https://qwen.ai/qwencode"),
        ("gemini_cli", "Gemini CLI", "GC", "#4285F4", "https://github.com/google-gemini/gemini-cli"),
        ("kiro", "Kiro AI", "KI", "#9146FF", "https://kiro.dev/"),
    ]),
    ("API Key Providers", KEY, [
        ("openrouter", "OpenRouter", "OR", "#6467F2", "https://openrouter.ai/"),
        ("glm_coding", "GLM Coding", "GL", "#1E88E5", "https://z.ai/"),
        ("glm_china", "GLM (China)", "GL", "#1565C0", "https://open.bigmodel.cn/"),
        ("kimi", "Kimi", "KM", "#0F172A", "https://platform.moonshot.ai/"),
        ("minimax", "Minimax Coding", "MM", "#E5397F", "https://www.minimax.io/"),
        ("minimax_cn", "Minimax (China)", "MM", "#C2185B", "https://platform.minimaxi.com/"),
        ("alibaba", "Alibaba", "AL", "#FF6A00", "https://www.alibabacloud.com/en/product/modelstudio"),
        ("alibaba_intl", "Alibaba Intl", "AL", "#F4511E", "https://modelstudio.console.alibabacloud.com/"),
        ("openai", "OpenAI", "OA", "#10A37F", "https://platform.openai.com/"),
        ("anthropic", "Anthropic", "AN", "#D97757", "https://console.anthropic.com/"),
        ("gemini", "Gemini", "GE", "#4285F4", "https://ai.google.dev/"),
        ("deepseek", "DeepSeek", "DS", "#4D6BFE", "https://platform.deepseek.com/"),
        ("groq", "Groq", "GQ", "#F55036", "https://console.groq.com/"),
        ("xai", "xAI (Grok)", "XA", "#111827", "https://console.x.ai/"),
        ("mistral", "Mistral", "MI", "#FF7000", "https://console.mistral.ai/"),
        ("perplexity", "Perplexity", "PX", "#20B2AA", "https://www.perplexity.ai/"),
        ("together", "Together AI", "TG", "#0F6FFF", "https://api.together.ai/"),
        ("fireworks", "Fireworks AI", "FW", "#7C3AED", "https://fireworks.ai/"),
        ("cerebras", "Cerebras", "CB", "#FF6B35", "https://cloud.cerebras.ai/"),
        ("cohere", "Cohere", "CO", "#39594D", "https://dashboard.cohere.com/"),
        ("nvidia_nim", "NVIDIA NIM", "NV", "#76B900", "https://build.nvidia.com/"),
        ("nebius", "Nebius AI", "NB", "#5B4BFF", "https://studio.nebius.com/"),
        ("siliconflow", "SiliconFlow", "SF", "#4B6BFB", "https://www.siliconflow.com/"),
        ("hyperbolic", "Hyperbolic", "HY", "#0E7490", "https://app.hyperbolic.xyz/"),
        ("deepgram", "Deepgram", "DG", "#13EF93", "https://deepgram.com/"),
        ("assemblyai", "AssemblyAI", "AA", "#2545D3", "https://www.assemblyai.com/"),
        ("chutes", "Chutes AI", "CH", "#1F2937", "https://chutes.ai/"),
        ("cloudflare", "Cloudflare Workers AI", "CF", "#F38020", "https://dash.cloudflare.com/"),
        ("huggingface", "Hugging Face", "HF", "#FFD21E", "https://huggingface.co/settings/tokens"),
        ("muse", "Meta Model API (Muse)", "MU", "#0866FF", "https://dev.meta.ai/products/meta-model-api"),
        ("bfl", "Black Forest Labs (Flux)", "BF", "#111827", "https://api.bfl.ai/"),
        ("ideogram", "Ideogram", "ID", "#7C3AED", "https://ideogram.ai/"),
        ("recraft", "Recraft", "RC", "#0EA5E9", "https://www.recraft.ai/"),
        ("stability", "Stability AI", "SA", "#7C3AED", "https://platform.stability.ai/"),
        ("fal", "Fal.ai", "FA", "#111827", "https://fal.ai/"),
        ("replicate", "Replicate", "RE", "#111827", "https://replicate.com/"),
        ("leonardo", "Leonardo", "LE", "#FF5C00", "https://leonardo.ai/"),
        ("pollinations", "Pollinations", "PO", "#22C55E", "https://pollinations.ai/"),
        ("veo", "Veo (عبر Gemini)", "VE", "#4285F4", "https://deepmind.google/models/veo/"),
        ("runway", "Runway", "RW", "#111827", "https://runwayml.com/"),
        ("luma", "Luma", "LU", "#111827", "https://lumalabs.ai/"),
        ("kling", "Kling", "KL", "#111827", "https://klingai.com/"),
        ("hailuo", "Hailuo", "HA", "#111827", "https://hailuoai.video/"),
        ("pika", "Pika", "PI", "#111827", "https://pika.art/"),
        ("seedance", "Seedance", "SD", "#111827", "https://seed.bytedance.com/"),
        ("elevenlabs", "ElevenLabs", "EL", "#111827", "https://elevenlabs.io/"),
        ("speechgen", "SpeechGen", "SG", "#0EA5E9", "https://speechgen.io/"),
        ("playht", "PlayHT", "PH", "#7C3AED", "https://play.ht/"),
    ]),
]

GROUP_TITLES = {OAUTH: "OAuth Providers", FREE: "Free Providers",
                KEY: "API Key Providers", COMPATIBLE: "API Key Compatible Providers"}


def entries():
    """(المفتاح، الاسم، الحروف، اللون، الموقع، النوع، اسم المجموعة)."""
    out = []
    for title, kind, rows in GROUPS:
        for key, name, mark, color, site in rows:
            out.append((key, name, mark, color, site, kind, title))
    return out


def mark_for(key):
    for item in entries():
        if item[0] == key:
            return item[2], item[3], item[6], item[5]
    return key[:2].upper(), "#2E7BFF", GROUP_TITLES[KEY], KEY

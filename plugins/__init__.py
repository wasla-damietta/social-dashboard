"""سجل الإضافات: لإضافة منصة أنشئ ملفاً جديداً هنا وأضف سطراً واحداً أدناه."""
from .bluesky import Bluesky
from .discord import Discord
from .mastodon import Mastodon
from .reddit import Reddit
from .telegram import Telegram
from .threads import Threads
from .whatsapp import WhatsApp
from .x import X
from .base import Plugin, PublishError
from .custom import JsonPlugin, TEMPLATE, describe, parse_spec, plugin_key

PLUGINS = {p.key: p for p in (Telegram(), Bluesky(), Mastodon(), Discord(),
                              X(), Threads(), WhatsApp(), Reddit())}

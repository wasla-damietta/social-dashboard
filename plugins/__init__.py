"""سجل الإضافات: لإضافة منصة أنشئ ملفاً جديداً هنا وأضف سطراً واحداً أدناه."""
from .bluesky import Bluesky
from .discord import Discord
from .facebook import Facebook
from .instagram import Instagram
from .mastodon import Mastodon
from .metaads import MetaAds
from .gworkspace import GoogleWorkspace
from .reddit import Reddit
from .telegram import Telegram
from .threads import Threads
from .tiktok import TikTok
from .whatsapp import WhatsApp
from .x import X
from .youtube import YouTube
from .base import Plugin, PublishError
from .custom import JsonPlugin, TEMPLATE, describe, parse_spec, plugin_key

PLUGINS = {p.key: p for p in (Telegram(), Facebook(), Instagram(), TikTok(), YouTube(),
                              Bluesky(), Mastodon(), Discord(), X(), Threads(), WhatsApp(),
                              Reddit(), MetaAds(), GoogleWorkspace())}

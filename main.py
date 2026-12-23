import base64
import json
import math
import os
import random
import re
import subprocess
import sys
import time
import tempfile
import zipfile
from datetime import date, datetime, timedelta
from urllib.parse import quote

import flet as ft
import flet.canvas as cv

try:  # flet 0.28: ft.WebView مُهمَل، والمكوّن نفسه في النواة
    from flet.core.webview import WebView as WebViewControl
except ImportError:  # إصدارات أخرى
    WebViewControl = ft.WebView
import httpx

from plugins import (PLUGINS as PUBLISHERS, TEMPLATE as PLUGIN_TEMPLATE, JsonPlugin,
                     PublishError, describe as plugin_describe, parse_spec, plugin_key)
from providers import IMAGE, KIND_NAME, PROVIDERS, TEXT, TEXT_PROVIDERS, VIDEO, ProviderError, Router
from providers import store
import agents as agents_mod
import panels
import secure
import api.client as api_client
import browser.page as browser_page
import browser.store as browser_store
import browser.window as browser_window

import version

BUILD = version.BUILD
SHARED_OPTION = getattr(version, "SHARED_OPTION", True)  # نسخة الكمبيوتر تبدأ فارغة

HOME_PAGE = "https://www.google.com"
ASSISTANT_SYSTEM = ("أنت مساعد داخل متصفح. تجيب بالعربية بإيجاز عملي، وتعتمد فقط على محتوى "
                    "الصفحة المعروضة. لا تخترع معلومات غير موجودة فيها.")

IMAGE_SIZES = [("ستوري 1080×1920", 1080, 1920), ("مربع 1080×1080", 1080, 1080),
               ("أفقي 1920×1080", 1920, 1080)]
ARABIC = re.compile(r"[\u0600-\u06FF]")
TRANSLATE_SYSTEM = ("You turn an Arabic description into one short, concrete English prompt for an "
                    "image model. Keep the subject, style and lighting. Reply with the English "
                    "prompt only: no quotes, no explanation, no extra lines.")


def arabic_prompt(text):
    return bool(ARABIC.search(text or ""))

BG, CARD, LINE, MUTED = "#070B2A", "#111A4A", "#26347A", "#9AA6D8"
BLUE, CYAN, PURPLE, GREEN = "#0A6CFF", "#19D3FF", "#8B2CF5", "#22E58A"

POPULAR = {
    "youtube": ("YouTube", "يوتيوب", "مشاركة الفيديوهات", "#FF0000", "YT"),
    "tiktok": ("TikTok", "تيك توك", "مقاطع الفيديو القصيرة", "#16161F", "TT"),
    "instagram": ("Instagram", "انستجرام", "صور وفيديوهات", "#D6249F", "IG"),
    "telegram": ("Telegram", "تيليجرام", "قنوات ومجموعات", "#229ED9", "TG"),
    "facebook": ("Facebook", "فيسبوك", "الصفحات والمجموعات", "#1877F2", "FB"),
    "x": ("X", "إكس", "منشورات وتغريدات", "#000000", "X"),
    "threads": ("Threads", "ثريدز", "محتوى نصي ومرئي", "#222222", "TH"),
    "twitch": ("Twitch", "تويتش", "بثوث مباشرة", "#9146FF", "TW"),
}
OTHERS = (
    "Snapchat,LinkedIn,Pinterest,Reddit,WhatsApp,Discord,WeChat,Line,Viber,Signal,"
    "Vimeo,Dailymotion,Kick,Rumble,Steam,Epic Games,PlayStation,Xbox,Nintendo,Roblox,"
    "Fortnite,Minecraft,PUBG,Call of Duty,Valorant,League of Legends,Genshin Impact,"
    "EA Sports,Ubisoft,Riot Games,Mobile Legends,Free Fire,Flickr,DeviantArt,Behance,"
    "Dribbble,Medium,Substack,SoundCloud,Spotify,Apple Music,Etsy,eBay,Amazon,Shopify,"
    "Upwork,Fiverr,GitHub,GitLab,Stack Overflow,Quora,Clubhouse,Mastodon,Bluesky,Tumblr,"
    "VK,Weibo,Douyin,Likee,Bigo Live,Periscope,Patreon,Chess.com,Lichess,Codeforces,"
    "Truth Social,Kakao Talk,Zalo,Naver,Kuaishou,Xiaohongshu,Lemon8,BeReal,Nextdoor,Hive,"
    "Lemmy,Goodreads,Letterboxd,Dev.to,Hashnode,Ko-fi,Product Hunt,WordPress,Blogger,WhatsApp Business"
).split(",")

COLORS = ["#0A6CFF", "#8B2CF5", "#10A86C", "#E58A00", "#D63A5A", "#0E8FA8"]
ALL = dict(POPULAR)
for number, other in enumerate(OTHERS):
    ALL[other.lower()] = (other, other, "", COLORS[number % len(COLORS)], other[:2].upper())

# الحقول المطلوبة للربط الفعلي
FIELDS = {
    "youtube": [("channel", "رابط القناة أو @الاسم"), ("key", "مفتاح API (اختياري)")],
    "telegram": [("chat", "رابط القناة العامة أو @الاسم")],
    "facebook": [("token", "رمز وصول الصفحة (Page Access Token)")],
    "instagram": [("token", "رمز وصول Instagram (حساب أعمال أو صانع محتوى)")],
}
# صفحة استخراج المفتاح لكل منصة
HELP = {
    "youtube": "https://console.cloud.google.com/apis/library/youtube.googleapis.com",
    "facebook": "https://developers.facebook.com/tools/explorer/",
    "instagram": "https://developers.facebook.com/apps/",
}
FIELDS.update({
    "tiktok": [("user", "اسم المستخدم مثل @name")],
    "reddit": [("user", "اسم المستخدم دون u/")],
    "dailymotion": [("user", "اسم المستخدم")],
    "gitlab": [("user", "اسم المستخدم")],
    "chess.com": [("user", "اسم المستخدم")],
    "lichess": [("user", "اسم المستخدم")],
    "codeforces": [("user", "اسم المستخدم (handle)")],
    "threads": [("user", "اسم المستخدم مثل @name")],
    "pinterest": [("user", "اسم المستخدم")],
    "github": [("user", "اسم المستخدم")],
    "bluesky": [("user", "المعرّف مثل name.bsky.social")],
    "mastodon": [("user", "الحساب مثل name@mastodon.social")],
})
FIELDS.update({
    "twitch": [("client_id", "Client ID من Twitch Developer"),
               ("client_secret", "Client Secret (سري)"),
               ("user", "اسم القناة (اتركه فاضي لو المفتاح لحسابك)")],
    "steam": [("key", "مفتاح Steam Web API"),
              ("steamid", "SteamID64 أو اسم البروفايل")],
    "discord": [("bot", "توكن بوت ديسكورد (سري)"), ("guild", "معرّف السيرفر")],
    "kick": [("client_id", "Client ID من تطبيق Kick"), ("client_secret", "Client Secret (سري)"),
             ("user", "اسم القناة")],
    "facebook gaming": [("page", "اسم أو معرّف صفحة الألعاب"),
                        ("token", "توكن وصول الصفحة (سري)")],
})
HELP.update({
    "kick": "https://kick.com/settings/developer",
    "facebook gaming": "https://developers.facebook.com/tools/explorer/",
    "twitch": "https://dev.twitch.tv/console/apps",
    "steam": "https://steamcommunity.com/dev/apikey",
    "discord": "https://discord.com/developers/applications",
})
SECRET_FIELDS = {"key", "token", "client_secret", "bot", "secret"}
RELIABLE = set(FIELDS)  # منصات لها قراءة مخصصة، والباقي قراءة عامة تجريبية
AUTO = set(FIELDS)

METRICS = [
    ("views", "إجمالي المشاهدات", ft.Icons.VISIBILITY, ["#5B12B8", "#8B2CF5"]),
    ("followers", "إجمالي المتابعين", ft.Icons.GROUPS, ["#06348F", "#0A6CFF"]),
    ("likes", "إجمالي الإعجابات", ft.Icons.FAVORITE, ["#06603F", "#10A86C"]),
    ("comments", "إجمالي التعليقات", ft.Icons.CHAT, ["#9A5200", "#E58A00"]),
    ("posts", "إجمالي المنشورات", ft.Icons.ARTICLE, ["#8A1650", "#D63A7A"]),
]


def get_json(url, params):
    # لا نعرض الرابط في رسائل الخطأ لأنه يحتوي على المفاتيح
    try:
        response = httpx.get(url, params=params, timeout=20)
    except httpx.HTTPError:
        raise ValueError("تعذر الاتصال بالإنترنت")
    if response.status_code != 200:
        raise ValueError(f"رفضت المنصة الطلب ({response.status_code}). راجع البيانات")
    return response.json()


def last_part(text):
    """يقبل الرابط الكامل أو @الاسم ويعيد الاسم أو المعرّف."""
    return text.strip().split("?")[0].rstrip("/").split("/")[-1]


BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/128.0 Safari/537.36",
           "Accept-Language": "en-US,en;q=0.9", "Cookie": "SOCS=CAI"}
BLOCKED = "تعذرت قراءة الصفحة العامة. تأكد من الاسم أو حاول لاحقاً"


def get_page(url):
    try:
        response = httpx.get(url, headers=BROWSER, timeout=25, follow_redirects=True)
    except httpx.HTTPError:
        raise ValueError("تعذر الاتصال بالإنترنت")
    if response.status_code != 200:
        raise ValueError(BLOCKED)
    return response.text


def number(text):
    """'34,523 views' أو '1.2K subscribers' إلى رقم."""
    found = re.search(r"(\d[\d,.]*)\s*([KMB])?", text)
    if not found:
        raise ValueError(BLOCKED)
    scale = {None: 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[found[2]]
    return int(round(float(found[1].replace(",", "")) * scale))


def page_values(html, patterns):
    found = {name: re.search(pattern, html) for name, pattern in patterns.items()}
    data = {name: number(match[1]) for name, match in found.items() if match}
    if "followers" not in data:
        raise ValueError(BLOCKED)
    return data


def youtube_public(channel):
    name = last_part(channel)
    path = f"channel/{name}" if name.startswith("UC") else "@" + name.lstrip("@")
    return page_values(get_page(f"https://www.youtube.com/{path}/about"), {
        "followers": r'"subscriberCountText":"([^"]+)"',
        "views": r'"viewCountText":"([^"]+)"',
        "posts": r'"videoCountText":"([^"]+)"'})


def fetch_tiktok(c):
    name = last_part(c["user"]).lstrip("@")
    return page_values(get_page(f"https://www.tiktok.com/@{name}"), {
        "followers": r'"followerCount":(\d+)', "likes": r'"heartCount":(\d+)',
        "posts": r'"videoCount":(\d+)'})


def fetch_pinterest(c):
    name = last_part(c["user"]).lstrip("@")
    html = get_page(f"https://www.pinterest.com/{name}/")
    return page_values(html, {"followers": r'"follower_count":(\d+)', "posts": r'"pin_count":(\d+)'})


def fetch_youtube(c):
    if not c.get("key"):
        return youtube_public(c["channel"])
    api = "https://www.googleapis.com/youtube/v3/"
    who = last_part(c["channel"])
    query = {"id": who} if who.startswith("UC") else {"forHandle": who}
    items = get_json(api + "channels", {"part": "statistics,contentDetails",
                                        "key": c["key"], **query}).get("items")
    if not items:
        raise ValueError("لم يتم العثور على القناة")
    s = items[0]["statistics"]
    data = {"views": int(s.get("viewCount", 0)), "posts": int(s.get("videoCount", 0))}
    if not s.get("hiddenSubscriberCount"):
        data["followers"] = int(s.get("subscriberCount", 0))
    # الإعجابات والتعليقات: لآخر 50 فيديو
    try:
        uploads = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        videos = get_json(api + "playlistItems", {"part": "contentDetails", "maxResults": 50,
                                                  "playlistId": uploads, "key": c["key"]})
        ids = ",".join(v["contentDetails"]["videoId"] for v in videos["items"])
        stats = get_json(api + "videos", {"part": "statistics", "id": ids, "key": c["key"]})
        for field, name in (("likes", "likeCount"), ("comments", "commentCount")):
            data[field] = sum(int(v["statistics"].get(name, 0)) for v in stats["items"])
    except (ValueError, KeyError):
        pass
    return data


def parse_telegram(html):
    found = re.search(r'tgme_page_extra">\s*([\d\s]+?)\s*(?:subscriber|member)', html)
    if not found:
        raise ValueError("لم أجد عدد المشتركين. تأكد أن القناة عامة")
    return int("".join(found.group(1).split()))


def fetch_telegram(c):
    # من صفحة القناة العامة، دون أي مفتاح
    name = last_part(c["chat"]).lstrip("@")
    try:
        response = httpx.get(f"https://t.me/{name}", timeout=20,
                             headers={"Accept-Language": "en"})
    except httpx.HTTPError:
        raise ValueError("تعذر الاتصال بالإنترنت")
    return {"followers": parse_telegram(response.text)}


def fetch_facebook(c):
    result = get_json("https://graph.facebook.com/me",
                      {"fields": "followers_count", "access_token": c["token"]})
    if "followers_count" not in result:
        raise ValueError("استخدم رمز وصول صفحة وليس حساباً شخصياً")
    return {"followers": int(result["followers_count"])}


def fetch_instagram(c):
    if not c.get("token"):
        # حساب باسم المستخدم فقط: قراءة عامة بدل ما نفشل
        return fetch_instagram_public(c)
    api = "https://graph.instagram.com/me"
    me = get_json(api, {"fields": "followers_count", "access_token": c["token"]})
    data = {"followers": int(me["followers_count"])}
    try:  # لآخر 50 منشور
        media = get_json(api + "/media", {"fields": "like_count,comments_count", "limit": 50,
                                          "access_token": c["token"]})["data"]
        data["likes"] = sum(m.get("like_count", 0) for m in media)
        data["comments"] = sum(m.get("comments_count", 0) for m in media)
    except (ValueError, KeyError):
        pass
    return data


def fetch_github(c):
    user = last_part(c["user"]).lstrip("@")
    return {"followers": int(get_json(f"https://api.github.com/users/{user}", {})["followers"])}


def fetch_bluesky(c):
    profile = get_json("https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile",
                       {"actor": last_part(c["user"]).lstrip("@")})
    return {"followers": int(profile["followersCount"])}


def fetch_mastodon(c):
    user, _, server = c["user"].strip().lstrip("@").partition("@")
    if not server:
        raise ValueError("اكتب الحساب مع اسم الخادم")
    account = get_json(f"https://{server}/api/v1/accounts/lookup", {"acct": user})
    return {"followers": int(account["followers_count"])}


def get_json_ua(url):
    """JSON من موقع يرفض الطلبات دون متصفح."""
    try:
        return json.loads(get_page(url))
    except json.JSONDecodeError:
        raise ValueError(BLOCKED)


def pick(data, **paths):
    """يقتطع الأرقام الموجودة فقط، ويشترط وجود المتابعين."""
    out = {}
    for name, path in paths.items():
        value = data
        for step in path.split("."):
            value = value.get(step) if isinstance(value, dict) else None
        if value is not None:
            out[name] = int(value)
    if "followers" not in out:
        raise ValueError(BLOCKED)
    return out


def user_name(c):
    return last_part(c["user"]).lstrip("@")


def fetch_reddit(c):
    data = get_json_ua(f"https://www.reddit.com/user/{user_name(c)}/about.json")
    return pick(data.get("data", {}), followers="subreddit.subscribers")


def fetch_dailymotion(c):
    data = get_json(f"https://api.dailymotion.com/user/{user_name(c)}",
                    {"fields": "followers_total,videos_total,views_total"})
    return pick(data, followers="followers_total", posts="videos_total", views="views_total")


def fetch_gitlab(c):
    found = get_json("https://gitlab.com/api/v4/users", {"username": user_name(c)})
    if not found:
        raise ValueError("لم يتم العثور على الحساب")
    return pick(get_json(f"https://gitlab.com/api/v4/users/{found[0]['id']}", {}),
                followers="followers")


def fetch_chess(c):
    return pick(get_json_ua(f"https://api.chess.com/pub/player/{user_name(c).lower()}"),
                followers="followers")


def fetch_lichess(c):
    return pick(get_json(f"https://lichess.org/api/user/{user_name(c)}", {}),
                followers="nbFollowers", posts="count.all")


def fetch_codeforces(c):
    data = get_json("https://codeforces.com/api/user.info", {"handles": user_name(c)})
    return pick(data["result"][0], followers="friendOfCount")


GENERIC_PATTERNS = (
    r'"(?:followers?_?[cC]ount|followerCount|subscriberCount|fans?Count|follower_count)"\s*:\s*"?(\d+)',
    r'([\d.,]+\s*[KMB]?)\s*(?:Followers|followers|Subscribers|subscribers|Fans|fans)\b',
    r'([\d.,]+\s*[KMB]?)\s*(?:متابع|مشترك|معجب)',
)


def generic_count(html):
    """يحاول إيجاد عدد المتابعين في صفحة عامة، وإلا يعيد None."""
    for pattern in GENERIC_PATTERNS:
        for found in re.finditer(pattern, html):
            try:
                return number(found[1])
            except ValueError:
                continue
    return None


def fetch_generic(c):
    manual = (c.get("manual") or "").replace(",", "").strip()
    try:
        count = generic_count(get_page(c["url"].strip()))
        if count is None:
            raise ValueError("لم أجد العدد في هذه الصفحة. المنصة تطلب تسجيل دخول أو تحجب القراءة")
    except ValueError:
        if manual.isdecimal():
            return {"followers": int(manual)}
        raise
    return {"followers": count}


def fetch_og(url, label):
    """يقرأ العدد من وصف الصفحة العامة، مثل: 1.2K Followers."""
    html = get_page(url)
    found = re.search(r'content="([\d.,]+[KMB]?)\s*' + label, html, re.I)
    if not found:
        raise ValueError(BLOCKED)
    return {"followers": number(found[1])}


def fetch_threads(c):
    return fetch_og(f"https://www.threads.net/@{last_part(c['user']).lstrip('@')}", "Followers")


def fetch_instagram_public(c):
    return fetch_og(f"https://www.instagram.com/{last_part(c['user']).lstrip('@')}/", "Followers")


def get_json_h(url, params, headers):
    """GET مع هيدرز (توكن/Client-Id) ورسائل خطأ عربية."""
    try:
        response = httpx.get(url, params=params, headers=headers, timeout=20)
    except httpx.HTTPError:
        raise ValueError("تعذر الاتصال بالإنترنت")
    if response.status_code in (401, 403):
        raise ValueError("المفتاح أو الرمز غير صحيح أو غير مسموح له")
    if response.status_code == 429:
        raise ValueError("تجاوزت حد المنصة، حاول لاحقاً")
    if response.status_code != 200:
        raise ValueError(f"رفضت المنصة الطلب ({response.status_code})")
    return response.json()


def post_form(url, data):
    try:
        response = httpx.post(url, data=data, timeout=20)
    except httpx.HTTPError:
        raise ValueError("تعذر الاتصال بالإنترنت")
    if response.status_code in (400, 401, 403):
        raise ValueError("بيانات الاعتماد غير صحيحة")
    if response.status_code != 200:
        raise ValueError(f"رفضت المنصة الطلب ({response.status_code})")
    return response.json()


def fetch_twitch(c):
    """تويتش (Helix): متابعين + مشاهدين البث الحالي.
    «المشاهدات» هنا معناها مشاهدو البث اللحظي، مش إجمالي مشاهدات تاريخية."""
    token = post_form("https://id.twitch.tv/oauth2/token",
                      {"client_id": c["client_id"], "client_secret": c["client_secret"],
                       "grant_type": "client_credentials"}).get("access_token")
    if not token:
        raise ValueError("تويتش لم يرجع رمز وصول")
    head = {"Client-Id": c["client_id"], "Authorization": f"Bearer {token}"}
    login = last_part(c.get("user") or "").lstrip("@")
    if login:
        found = get_json_h("https://api.twitch.tv/helix/users", {"login": login}, head)
    else:
        found = get_json_h("https://api.twitch.tv/helix/users", None, head)
    users = (found or {}).get("data") or []
    if not users:
        raise ValueError("مفيش قناة تويتش بالاسم ده")
    uid = users[0]["id"]
    total = get_json_h("https://api.twitch.tv/helix/channels/followers",
                       {"broadcaster_id": uid}, head).get("total")
    streams = (get_json_h("https://api.twitch.tv/helix/streams",
                          {"user_id": uid}, head) or {}).get("data") or []
    return {"followers": total,
            "views": streams[0].get("viewer_count") if streams else 0,
            "live": 1 if streams else 0}


def fetch_steam(c):
    """ستيم: عدد الألعاب + ساعات اللعب (تُعرض في خانة المشاهدات) + حالة الحساب."""
    key = c["key"]
    steamid = last_part(c.get("steamid") or "")
    if not steamid.isdigit():
        found = get_json_h("https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1/",
                           {"key": key, "vanityurl": steamid}, {})
        steamid = str(((found or {}).get("response") or {}).get("steamid") or "")
        if not steamid:
            raise ValueError("مش لاقي حساب Steam بالاسم ده")
    players = ((get_json_h("https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/",
                           {"key": key, "steamids": steamid}, {}) or {})
               .get("response") or {}).get("players") or []
    if not players:
        raise ValueError("مفيش حساب Steam بالمعرّف ده")
    owned = ((get_json_h("https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/",
                         {"key": key, "steamid": steamid, "include_appinfo": 0}, {}) or {})
             .get("response") or {})
    games = owned.get("game_count") or len(owned.get("games") or [])
    minutes = sum(int(game.get("playtime_forever") or 0)
                  for game in (owned.get("games") or []))
    return {"posts": games, "views": minutes // 60}


def fetch_discord(c):
    """ديسكورد: أعضاء السيرفر + الموجودين دلوقتي (بوت لازم يكون في السيرفر)."""
    head = {"Authorization": f"Bot {c['bot']}"}
    guild = get_json_h(f"https://discord.com/api/v10/guilds/{last_part(c['guild'])}",
                       {"with_counts": "true"}, head) or {}
    members = guild.get("approximate_member_count")
    if members is None:
        raise ValueError("ديسكورد مش راجع عدد الأعضاء — تأكد إن البوت جوه السيرفر")
    return {"followers": members,
            "views": guild.get("approximate_presence_count") or 0}


def fetch_kick(c):
    """كيك: توكن تطبيق من id.kick.com ثم القناة من api.kick.com (API رسمي).
    محتاج تطبيق مطوّر في Kick بصلاحية قراءة القنوات."""
    token = post_form("https://id.kick.com/oauth/token",
                      {"grant_type": "client_credentials",
                       "client_id": c["client_id"], "client_secret": c["client_secret"]}
                      ).get("access_token")
    if not token:
        raise ValueError("كيك لم يرجع رمز وصول")
    head = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    slug = last_part(c.get("user") or "").lstrip("@")
    data = get_json_h("https://api.kick.com/public/v1/channels",
                      {"slug": slug} if slug else None, head) or {}
    rows = data.get("data") or []
    if not rows:
        raise ValueError("مفيش قناة كيك بالاسم ده")
    channel = rows[0]
    live = channel.get("stream") or {}
    return {"followers": channel.get("followers_count"),
            "views": live.get("viewer_count") or 0,
            "live": 1 if live.get("is_live") else 0}


def fetch_facebook_gaming(c):
    """فيسبوك جيمنج: صفحة ألعاب عبر Graph API بتوكن صفحة."""
    page = last_part(c.get("page") or "")
    data = get_json_h("https://graph.facebook.com/v19.0/" + page,
                      {"fields": "followers_count,name", "access_token": c["token"]}, {})
    if data.get("followers_count") is None:
        raise ValueError("الصفحة مش راجعة عدد متابعين — تأكد من صلاحية التوكن")
    return {"followers": data.get("followers_count"), "handle": data.get("name")}


FETCHERS = {"reddit": fetch_reddit, "dailymotion": fetch_dailymotion, "gitlab": fetch_gitlab,
            "chess.com": fetch_chess, "lichess": fetch_lichess, "codeforces": fetch_codeforces,
            "threads": fetch_threads, "tiktok": fetch_tiktok, "pinterest": fetch_pinterest,
            "youtube": fetch_youtube, "telegram": fetch_telegram,
            "facebook": fetch_facebook, "instagram": fetch_instagram,
            "github": fetch_github, "bluesky": fetch_bluesky, "mastodon": fetch_mastodon}
GENERIC_FIELDS = [("url", "رابط الحساب العام"),
                  ("manual", "العدد يدوياً (اختياري، يُستخدم إن فشلت القراءة)")]
for platform in ALL:
    FIELDS.setdefault(platform, GENERIC_FIELDS)
    FETCHERS.setdefault(platform, fetch_generic)
FETCHERS.update({"twitch": fetch_twitch, "steam": fetch_steam, "discord": fetch_discord,
                 "kick": fetch_kick, "facebook gaming": fetch_facebook_gaming})
AUTO = set(FIELDS)



SHARED_URL = ("https://raw.githubusercontent.com/wasla-damietta/"
              "agaeb-elbahr-metrics/main/data/metrics.json")


def load_shared():
    return get_json(SHARED_URL, {})


def merge_shared(data, accounts, stats, history, errors, hidden):
    """يضيف أرقام الملف المشترك دون استبدال ما ربطه المستخدم بنفسه."""
    for key, info in data.get("platforms", {}).items():
        mine = key in accounts and not accounts[key].get("shared")
        if not panels.shared_show(key, info, key in ALL, key in hidden, mine):
            continue
        accounts[key] = {"shared": True}
        stats[key] = {m: info[m] for m in ("followers", "views", "likes", "comments", "posts", "handle")
                      if info.get(m) is not None}
        if info.get("stale"):
            errors[key] = "تعذرت قراءة المنصة، وهذا آخر رقم معروف"
        else:
            errors.pop(key, None)
    for day in data.get("history", []):
        for key, value in day.get("followers", {}).items():
            if value is not None and accounts.get(key, {}).get("shared"):
                history.setdefault(day["date"], {})[key] = value


RELEASE_URL = "https://api.github.com/repos/wasla-damietta/social-dashboard/releases/latest"
LINKS = {
    "youtube": "https://www.youtube.com/{}", "tiktok": "https://www.tiktok.com/{}",
    "instagram": "https://www.instagram.com/{}", "telegram": "https://t.me/{}",
    "pinterest": "https://www.pinterest.com/{}", "rumble": "https://rumble.com/c/{}",
    "patreon": "https://www.patreon.com/{}", "github": "https://github.com/{}",
    "bluesky": "https://bsky.app/profile/{}",
}


def account_link(key, creds, data):
    if (creds or {}).get("url"):
        return creds["url"]
    handle = data.get("handle") or creds.get("channel") or creds.get("chat") or creds.get("user")
    if base(key) not in LINKS or not handle:
        return None
    handle = last_part(handle)
    if base(key) == "telegram":
        handle = handle.lstrip("@")
    if base(key) == "youtube" and handle.startswith("UC"):
        handle = "channel/" + handle
    return LINKS[base(key)].format(handle)


def find_update(current):
    """يعيد (رقم الإصدار، رابط APK) إن وُجد إصدار أحدث."""
    release = get_json(RELEASE_URL, {})
    number = int(release["tag_name"].lstrip("v"))
    for asset in release.get("assets", []):
        if number > current and asset["name"].endswith(".apk"):
            return number, asset["browser_download_url"]
    return None


DESKTOP_RELEASES = ("https://api.github.com/repos/wasla-damietta/social-dashboard/"
                    "releases?per_page=30")


def find_desktop_update(current):
    """أحدث إصدار ويندوز (desktop-N) أكبر من الحالي: (الرقم، رابط zip) أو None."""
    best = None
    for release in get_json(DESKTOP_RELEASES, {}):
        tag = str(release.get("tag_name", ""))
        if not tag.startswith("desktop-") or release.get("draft"):
            continue
        number = int(tag.split("-", 1)[1])
        for asset in release.get("assets", []):
            if asset["name"].endswith(".zip") and number > current \
                    and (best is None or number > best[0]):
                best = (number, asset["browser_download_url"])
    return best


def app_folder():
    """مجلد تشغيل التطبيق على ويندوز (مجلد ملف exe الجاري)."""
    import ctypes
    buffer = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetModuleFileNameW(None, buffer, 1024)
    return buffer.value


def find_payload(root, exe_name):
    """المجلد داخل الأرشيف الذي يحوي ملف التشغيل."""
    for folder, _, files in os.walk(root):
        if any(f.lower() == exe_name.lower() for f in files):
            return folder
    return None


def update_script(source, target, exe_path, pid):
    return ("@echo off\r\n"
            f":wait\r\ntasklist /FI \"PID eq {pid}\" 2>NUL | find \"{pid}\" >NUL\r\n"
            "if not errorlevel 1 (timeout /t 1 /nobreak >NUL & goto wait)\r\n"
            f"robocopy \"{source}\" \"{target}\" /E /IS /IT /R:3 /W:1 >NUL\r\n"
            f"start \"\" \"{exe_path}\"\r\n"
            f"rmdir /S /Q \"{os.path.dirname(source)}\" 2>NUL\r\n")


def install_desktop_update(url, progress=lambda text: None):
    """ينزّل الإصدار ويجهّز نص الاستبدال ويشغّله؛ يعيد True عند البدء."""
    exe_path = app_folder()
    target = os.path.dirname(exe_path)
    probe = os.path.join(target, ".write-test")
    try:
        with open(probe, "w") as handle:
            handle.write("x")
        os.remove(probe)
    except OSError:
        raise ValueError("لا توجد صلاحية للكتابة في مجلد التطبيق، انقله إلى مجلد عادي")
    work = tempfile.mkdtemp(prefix="socialcounter-")
    archive = os.path.join(work, "update.zip")
    progress("جاري التنزيل...")
    try:
        with httpx.stream("GET", url, timeout=120, follow_redirects=True) as response:
            if response.status_code != 200:
                raise ValueError("تعذر تنزيل التحديث")
            with open(archive, "wb") as out:
                for chunk in response.iter_bytes():
                    out.write(chunk)
    except httpx.HTTPError:
        raise ValueError("تعذر تنزيل التحديث")
    progress("جاري التجهيز...")
    extracted = os.path.join(work, "files")
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(extracted)
    source = find_payload(extracted, os.path.basename(exe_path))
    if not source:
        raise ValueError("ملف التحديث غير مناسب")
    script = os.path.join(work, "update.bat")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write(update_script(source, target, exe_path, os.getpid()))
    subprocess.Popen(["cmd", "/c", script], creationflags=0x00000008 | 0x00000200,
                     close_fds=True)
    return True


def follower_delta(history, key, days, today=None):
    """فرق متابعي حساب خلال آخر days يوماً (أو None إن لم تتوفر قراءتان)."""
    today = today or date.today()
    since = str(today - timedelta(days=days))
    points = sorted(d for d in history if d >= since and key in history[d])
    return history[points[-1]][key] - history[points[0]][key] if len(points) > 1 else None


GAME_KEYS = "twitch kick steam epic_games playstation xbox nintendo roblox fortnite minecraft " \
            "pubg call_of_duty valorant league_of_legends genshin_impact ea_sports ubisoft " \
            "riot_games mobile_legends free_fire chess.com lichess".split()


def daily_change(history, key):
    days = sorted(d for d in history if key in history[d])
    return history[days[-1]][key] - history[days[-2]][key] if len(days) > 1 else None


def report_text(accounts, stats, history):
    lines = [f"تقرير المنصات {date.today()}"]
    since = str(date.today() - timedelta(days=7))
    for key in order_keys(accounts):
        value = stats.get(key, {}).get("followers")
        if value is None:
            continue
        week = sorted(d for d in history if d >= since and key in history[d])
        change = f" ({value - history[week[0]][key]:+d} هذا الأسبوع)" if len(week) > 1 else ""
        lines.append(f"{account_name(key, accounts[key])}: {value:,}{change}")
    lines.append(f"الإجمالي: {total(stats, 'followers') or 0:,}")
    return "\n".join(lines)


CATEGORIES = {
    "تواصل": "instagram tiktok facebook x threads telegram snapchat linkedin reddit whatsapp "
             "discord wechat line viber signal mastodon bluesky tumblr vk weibo clubhouse quora "
             "truth_social kakao_talk zalo naver kuaishou xiaohongshu lemon8 bereal "
             "nextdoor hive lemmy whatsapp_business",
    "فيديو": "youtube twitch vimeo dailymotion kick rumble douyin likee bigo_live periscope",
    "ألعاب": "steam epic_games playstation xbox nintendo roblox fortnite minecraft pubg "
             "call_of_duty valorant league_of_legends genshin_impact ea_sports ubisoft "
             "riot_games mobile_legends free_fire chess.com lichess",
    "محتوى": "pinterest flickr deviantart behance dribbble medium substack soundcloud spotify "
             "apple_music patreon goodreads letterboxd dev.to hashnode ko-fi wordpress blogger",
    "تجارة وأعمال": "product_hunt codeforces etsy ebay amazon shopify upwork fiverr github gitlab stack_overflow",
}
CATEGORIES = {title: [k.replace("_", " ") for k in keys.split()]
              for title, keys in CATEGORIES.items()}


def base(key):
    """«youtube#2» هو الحساب الثاني على منصة youtube."""
    return key.split("#")[0]


def number_of(key):
    """رقم الحساب بعد # — ولو اللاحقة اسم (مثل #adham) بترجع 1."""
    if "#" not in key:
        return 1
    part = key.split("#", 1)[1]
    return int(part) if part.isdigit() else 1


def plat(key):
    return ALL[base(key)]


def order_keys(accounts):
    names = list(ALL)
    return sorted(accounts, key=lambda k: (names.index(base(k)), number_of(k)))


def next_key(accounts, platform):
    if platform not in accounts:
        return platform
    n = 2
    while f"{platform}#{n}" in accounts:
        n += 1
    return f"{platform}#{n}"


def account_name(key, creds, arabic=False):
    name = plat(key)[1 if arabic else 0]
    label = (creds or {}).get("label")
    if label:
        return f"{name} · {label}"
    return f"{name} {number_of(key)}" if "#" in key else name


def shade(color, key):
    """يفتّح لون المنصة قليلاً لكل حساب إضافي حتى تتميز الخطوط."""
    mix = min(0.25 * (number_of(key) - 1), 0.6)
    channels = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{int(c + (255 - c) * mix):02X}" for c in channels)


def line_color(key):
    return shade(CYAN if base(key) in ("x", "tiktok", "threads") else plat(key)[3], key)


def weekly_summary(accounts, stats, history):
    """ملخص أسبوعي بقواعد ثابتة: من نما ومن توقف."""
    since = str(date.today() - timedelta(days=7))
    changes = []
    for key in order_keys(accounts):
        days = sorted(d for d in history if d >= since and key in history[d])
        if len(days) > 1:
            changes.append((history[days[-1]][key] - history[days[0]][key], key))
    if not changes:
        return []

    def name(key):
        return account_name(key, accounts.get(key), True)

    best, worst = max(changes), min(changes)
    lines = [f"أفضل نمو هذا الأسبوع: {name(best[1])} ({best[0]:+,})"]
    if worst[1] != best[1]:
        lines.append(f"الأقل نمواً: {name(worst[1])} ({worst[0]:+,})")
    flat = [name(k) for change, k in changes if change == 0]
    if flat:
        lines.append("بلا تغير: " + "، ".join(flat))
    lines.append(f"إجمالي التغير: {sum(c for c, _ in changes):+,}")
    return lines


def links_text(accounts, stats):
    lines = []
    for key in order_keys(accounts):
        link = account_link(key, accounts[key], stats.get(key, {}))
        if link:
            lines.append(f"{account_name(key, accounts[key])}: {link}")
    return "\n".join(lines)


def parse_amount(text):
    try:
        value = float((text or "").strip().replace(",", ".").replace("،", "."))
    except ValueError:
        return None
    return value if value > 0 else None


AI_URL = "https://api.anthropic.com/v1/messages"
AI_MODEL = "claude-haiku-5-5"
AI_SYSTEM = ("أنت مساعد محترف لصناعة المحتوى على وسائل التواصل. اكتب بإيجاز وبأسلوب عملي "
             "جاهز للنشر، ولا تذكر أنك ذكاء اصطناعي، ولا تختلق أرقاماً.")


FREE, MIXED, PAID = "مجاني", "مجاني + مدفوع", "مدفوع"
AI_TOOLS = {
    "نشر وأتمتة وتحليل": [
        ("Postiz", "https://postiz.com", "إدارة ونشر (مفتوح المصدر)", MIXED),
        ("Zernio", "https://zernio.com", "واجهة واحدة لعدة منصات", MIXED),
        ("Activepieces", "https://www.activepieces.com", "أتمتة مفتوحة المصدر", MIXED),
        ("Dify", "https://dify.ai", "بناء مساعدين وأدوات ذكاء", MIXED),
        ("vidIQ", "https://vidiq.com", "تحليل وSEO ليوتيوب", MIXED),
        ("Ollama", "https://ollama.com", "تشغيل النماذج محلياً", FREE),
        ("Groq", "https://console.groq.com", "نصوص سريعة بواجهة برمجية", MIXED),
        ("OpenRouter", "https://openrouter.ai", "نماذج كثيرة بمفتاح واحد", MIXED),
    ],
    "وكلاء ومساعدون آخرون": [
        ("Muse (Meta)", "https://ai.meta.com/muse/", "وكيل شخصي من Meta", MIXED),
        ("Manus", "https://manus.im", "وكيل ينفذ مهام كاملة", MIXED),
        ("Genspark", "https://www.genspark.ai", "بحث ووكيل مهام", MIXED),
        ("Z.ai", "https://chat.z.ai", "مساعد GLM", FREE),
        ("You.com", "https://you.com", "بحث ومحادثة", MIXED),
        ("Phind", "https://www.phind.com", "بحث للمبرمجين", MIXED),
        ("Devin", "https://devin.ai", "مهندس برمجيات آلي", PAID),
        ("Windsurf", "https://windsurf.com", "محرر برمجة بالذكاء", MIXED),
        ("Abacus AI", "https://abacus.ai", "مساعد ووكلاء", PAID),
        ("Higgsfield", "https://higgsfield.ai", "فيديو سينمائي", MIXED),
        ("Napkin AI", "https://www.napkin.ai", "رسوم ومخططات من النص", MIXED),
        ("Black Forest Labs", "https://bfl.ai", "نماذج صور FLUX", MIXED),
        ("Pollinations", "https://pollinations.ai", "صور مجانية بلا حساب", FREE),
    ],
    "كتابة ومحادثة": [
        ("ChatGPT", "https://chatgpt.com", "محادثة وكتابة", MIXED),
        ("Claude", "https://claude.ai", "كتابة وتحليل", MIXED),
        ("Gemini", "https://gemini.google.com", "مساعد Google", MIXED),
        ("Copilot", "https://copilot.microsoft.com", "مساعد Microsoft", MIXED),
        ("Perplexity", "https://www.perplexity.ai", "بحث بمصادر", MIXED),
        ("Grok", "https://grok.com", "مساعد xAI", MIXED),
        ("DeepSeek", "https://chat.deepseek.com", "محادثة وبرمجة", FREE),
        ("Le Chat", "https://chat.mistral.ai", "مساعد Mistral", MIXED),
        ("Meta AI", "https://www.meta.ai", "مساعد Meta", FREE),
        ("Qwen Chat", "https://chat.qwen.ai", "مساعد Alibaba", FREE),
        ("Kimi", "https://www.kimi.com", "مساعد Moonshot", FREE),
        ("HuggingChat", "https://huggingface.co/chat", "نماذج مفتوحة", FREE),
        ("Poe", "https://poe.com", "عدة نماذج في مكان واحد", MIXED),
        ("Character.AI", "https://character.ai", "شخصيات حوارية", MIXED),
        ("Jasper", "https://www.jasper.ai", "نصوص تسويقية", PAID),
        ("Copy.ai", "https://www.copy.ai", "نصوص إعلانية", MIXED),
        ("Writesonic", "https://writesonic.com", "نصوص ومقالات", MIXED),
        ("Rytr", "https://rytr.me", "كتابة سريعة", MIXED),
        ("QuillBot", "https://quillbot.com", "إعادة صياغة وتلخيص", MIXED),
        ("Grammarly", "https://www.grammarly.com", "تدقيق الإنجليزية", MIXED),
    ],
    "صور": [
        ("Midjourney", "https://www.midjourney.com", "صور فنية", PAID),
        ("Adobe Firefly", "https://firefly.adobe.com", "صور وتعديل", MIXED),
        ("Leonardo", "https://leonardo.ai", "صور وشخصيات", MIXED),
        ("Ideogram", "https://ideogram.ai", "نصوص داخل الصور", MIXED),
        ("Canva", "https://www.canva.com", "تصميم جاهز", MIXED),
        ("Krea", "https://www.krea.ai", "صور فورية", MIXED),
        ("Recraft", "https://www.recraft.ai", "شعارات وأيقونات", MIXED),
        ("Playground", "https://playground.com", "صور وتصميم", MIXED),
        ("Bing Image Creator", "https://www.bing.com/images/create", "صور من Microsoft", FREE),
        ("Microsoft Designer", "https://designer.microsoft.com", "تصميم من Microsoft", FREE),
        ("ImageFX", "https://labs.google/fx/tools/image-fx", "صور من Google", FREE),
        ("Whisk", "https://labs.google/fx/tools/whisk", "دمج صور بالأوصاف", FREE),
        ("NightCafe", "https://creator.nightcafe.studio", "صور فنية", MIXED),
        ("Lexica", "https://lexica.art", "صور وبحث أوصاف", MIXED),
        ("Freepik AI", "https://www.freepik.com/ai", "صور وتصاميم", MIXED),
        ("Clipdrop", "https://clipdrop.co", "تعديل وإزالة خلفية", MIXED),
        ("Photoroom", "https://www.photoroom.com", "صور منتجات", MIXED),
        ("remove.bg", "https://www.remove.bg", "إزالة الخلفية", MIXED),
        ("Fotor", "https://www.fotor.com", "تعديل صور", MIXED),
        ("Pixlr", "https://pixlr.com", "تعديل صور", MIXED),
        ("Magnific", "https://magnific.ai", "رفع جودة الصور", PAID),
        ("Upscayl", "https://upscayl.org", "رفع الجودة (برنامج مفتوح)", FREE),
    ],
    "فيديو": [
        ("Runway", "https://runwayml.com", "فيديو من نص أو صورة", MIXED),
        ("Sora", "https://sora.com", "فيديو من OpenAI", PAID),
        ("Google Flow", "https://labs.google/fx/tools/flow", "فيديو Veo من Google", PAID),
        ("Kling", "https://klingai.com", "فيديو من نص", MIXED),
        ("Pika", "https://pika.art", "فيديو قصير", MIXED),
        ("Luma Dream Machine", "https://lumalabs.ai/dream-machine", "فيديو سينمائي", MIXED),
        ("Hailuo", "https://hailuoai.video", "فيديو من MiniMax", MIXED),
        ("Vidu", "https://www.vidu.com", "فيديو من نص", MIXED),
        ("Hedra", "https://www.hedra.com", "شخصيات متحدثة", MIXED),
        ("HeyGen", "https://www.heygen.com", "مقدّم افتراضي", MIXED),
        ("Synthesia", "https://www.synthesia.io", "فيديو بمقدّم افتراضي", MIXED),
        ("D-ID", "https://www.d-id.com", "صور ناطقة", MIXED),
        ("CapCut", "https://www.capcut.com", "مونتاج وترجمة", MIXED),
        ("InVideo", "https://invideo.io", "فيديو من فكرة", MIXED),
        ("Descript", "https://www.descript.com", "مونتاج بالنص", MIXED),
        ("Pictory", "https://pictory.ai", "فيديو من مقال", PAID),
        ("Veed", "https://www.veed.io", "مونتاج وترجمة", MIXED),
        ("Kapwing", "https://www.kapwing.com", "مونتاج على المتصفح", MIXED),
        ("OpusClip", "https://www.opus.pro", "مقاطع قصيرة من فيديو طويل", MIXED),
        ("Vizard", "https://vizard.ai", "مقاطع قصيرة", MIXED),
        ("Lumen5", "https://lumen5.com", "فيديو من نص", MIXED),
        ("Fliki", "https://fliki.ai", "فيديو بصوت من نص", MIXED),
    ],
    "صوت وموسيقى": [
        ("ElevenLabs", "https://elevenlabs.io", "تعليق صوتي", MIXED),
        ("Suno", "https://suno.com", "أغاني وموسيقى", MIXED),
        ("Udio", "https://www.udio.com", "موسيقى", MIXED),
        ("Murf", "https://murf.ai", "تعليق صوتي", MIXED),
        ("PlayHT", "https://play.ht", "تعليق صوتي", MIXED),
        ("Speechify", "https://speechify.com", "قراءة النصوص بصوت", MIXED),
        ("Stable Audio", "https://stableaudio.com", "موسيقى ومؤثرات", MIXED),
        ("Mubert", "https://mubert.com", "موسيقى خلفية", MIXED),
        ("Soundraw", "https://soundraw.io", "موسيقى للفيديو", PAID),
        ("Moises", "https://moises.ai", "فصل الأصوات", MIXED),
        ("Podcastle", "https://podcastle.ai", "بودكاست", MIXED),
        ("Adobe Podcast", "https://podcast.adobe.com", "تنقية الصوت", FREE),
        ("Otter", "https://otter.ai", "تفريغ الاجتماعات", MIXED),
    ],
    "عروض وتصميم": [
        ("Gamma", "https://gamma.app", "عروض ومستندات", MIXED),
        ("Beautiful.ai", "https://www.beautiful.ai", "عروض تقديمية", PAID),
        ("Pitch", "https://pitch.com", "عروض فرق العمل", MIXED),
        ("Looka", "https://looka.com", "تصميم شعارات", PAID),
        ("Namelix", "https://namelix.com", "أسماء علامات", FREE),
    ],
    "برمجة": [
        ("GitHub Copilot", "https://github.com/features/copilot", "مساعد برمجة", MIXED),
        ("Cursor", "https://cursor.com", "محرر أكواد", MIXED),
        ("Replit", "https://replit.com", "برمجة وتطبيقات", MIXED),
        ("Lovable", "https://lovable.dev", "تطبيقات من وصف", MIXED),
        ("v0", "https://v0.dev", "واجهات من وصف", MIXED),
        ("Bolt", "https://bolt.new", "تطبيقات من وصف", MIXED),
    ],
    "بحث وإنتاجية": [
        ("NotebookLM", "https://notebooklm.google.com", "أسئلة على مستنداتك", MIXED),
        ("Elicit", "https://elicit.com", "بحث علمي", MIXED),
        ("Consensus", "https://consensus.app", "أبحاث بمصادر", MIXED),
        ("Fireflies", "https://fireflies.ai", "تدوين الاجتماعات", MIXED),
        ("Notion AI", "https://www.notion.com/product/ai", "ملاحظات ووثائق", PAID),
        ("Zapier", "https://zapier.com", "أتمتة المهام", MIXED),
        ("Make", "https://www.make.com", "أتمتة المهام", MIXED),
        ("n8n", "https://n8n.io", "أتمتة (يمكن استضافته مجاناً)", MIXED),
    ],
    "إدارة السوشيال": [
        ("Buffer", "https://buffer.com", "جدولة المنشورات", MIXED),
        ("Later", "https://later.com", "جدولة وإنستجرام", MIXED),
        ("Metricool", "https://metricool.com", "جدولة وتحليل", MIXED),
        ("Hootsuite", "https://www.hootsuite.com", "إدارة الحسابات", PAID),
        ("Predis", "https://predis.ai", "منشورات ومقاطع بالذكاء الاصطناعي", MIXED),
        ("Ocoya", "https://www.ocoya.com", "محتوى وجدولة", PAID),
    ],
}
TOOL_URL = {name: url for tools in AI_TOOLS.values() for name, url, *_ in tools}
PRICE_COLOR = {FREE: "#22E58A", MIXED: "#FFC531", PAID: "#FF8A65"}


def ai_prompt(mode, text, platform, language, numbers, kind="صورة", tool=""):
    where = f" لمنصة {platform}" if platform else ""
    if mode == "ideas":
        return (f"اقترح 5 أفكار منشورات{where} حول: {text}. "
                "لكل فكرة عنوان قصير وسطر يشرح المحتوى.")
    if mode == "prompt":
        target = f" لأداة {tool}" if tool else ""
        return (f"اكتب برومبت إنجليزياً احترافياً لتوليد {kind}{target} من هذه الفكرة: {text}. "
                "اذكر الأسلوب والإضاءة والتكوين (وللفيديو الحركة والمدة)، في فقرة واحدة جاهزة "
                "للنسخ، ثم سطراً عربياً قصيراً يشرح الفكرة.")
    if mode == "caption":
        return (f"اكتب وصفاً جذاباً{where} بلغة {language} لهذه الفكرة: {text}. "
                "ثم 8 وسوم مناسبة في سطر منفصل.")
    return (f"هذه أرقام حساباتي:\n{numbers}\n\nحلّلها باختصار: ما الملاحظ، وما أفضل 3 "
            "خطوات عملية للأسبوع القادم؟ لا تضف أرقاماً غير موجودة.")


def ai_text(data):
    parts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
    text = "".join(parts).strip()
    if not text:
        raise ValueError("رد فارغ من الخدمة")
    return text


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent"
COMPAT = {
    "openai": ("ChatGPT (OpenAI)", "https://api.openai.com/v1/chat/completions", "gpt-4o-mini",
               "platform.openai.com", "https://platform.openai.com/api-keys"),
    "deepseek": ("DeepSeek", "https://api.deepseek.com/chat/completions", "deepseek-chat",
                 "platform.deepseek.com", "https://platform.deepseek.com/api_keys"),
    "grok": ("Grok (xAI)", "https://api.x.ai/v1/chat/completions", "grok-4",
             "console.x.ai", "https://console.x.ai"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1/chat/completions", "mistral-small-latest",
                "console.mistral.ai", "https://console.mistral.ai/api-keys"),
    "perplexity": ("Perplexity", "https://api.perplexity.ai/chat/completions", "sonar",
                   "perplexity.ai/settings/api", "https://www.perplexity.ai/settings/api"),
    "qwen": ("Qwen (Alibaba)", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions",
             "qwen-plus", "modelstudio.console.alibabacloud.com",
             "https://modelstudio.console.alibabacloud.com"),
    "groq": ("Groq (سريع ومجاني بحد)", "https://api.groq.com/openai/v1/chat/completions",
             "llama-3.3-70b-versatile", "console.groq.com", "https://console.groq.com/keys"),
    "openrouter": ("OpenRouter (نماذج مجانية)", "https://openrouter.ai/api/v1/chat/completions",
                   "meta-llama/llama-3.3-70b-instruct:free", "openrouter.ai/keys",
                   "https://openrouter.ai/keys"),
    "ollama": ("Ollama (محلي على جهازك)", "http://localhost:11434/v1/chat/completions",
               "llama3.2", "ollama.com", "https://ollama.com"),
    "kimi": ("Kimi (Moonshot)", "https://api.moonshot.ai/v1/chat/completions", "kimi-k2-0905-preview",
             "platform.moonshot.ai", "https://platform.moonshot.ai/console/api-keys"),
}
KEY_NAME = {"claude": "ai_key", "gemini": "ai_key_gemini",
            **{name: f"ai_key_{name}" for name in COMPAT}}
PROVIDER_NAME = {"claude": "Claude (Anthropic)", "gemini": "Gemini (Google)",
                 **{name: info[0] for name, info in COMPAT.items()}}


def gemini_text(data):
    candidates = data.get("candidates") or [{}]
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts).strip()
    if not text:
        raise ValueError("رد فارغ أو محجوب من الخدمة. جرّب صياغة أخرى")
    return text


def compat_request(key, system, turns, provider, model):
    name, url, default = COMPAT[provider][:3]
    messages = [{"role": "system", "content": system}] + [
        {"role": r, "content": t} for r, t in turns]
    try:
        response = httpx.post(url, timeout=90, headers={
            "authorization": f"Bearer {key}", "content-type": "application/json"},
            json={"model": model or default, "messages": messages, "max_tokens": 1200})
    except httpx.HTTPError:
        raise ValueError("تعذر الاتصال بالإنترنت")
    if response.status_code in (401, 403):
        raise ValueError("المفتاح غير صحيح أو غير مسموح له")
    if response.status_code == 429:
        raise ValueError("تجاوزت الحد أو نفد الرصيد، حاول لاحقاً")
    if response.status_code != 200:
        raise ValueError(f"رفضت {name} الطلب ({response.status_code}). "
                         "قد يكون اسم النموذج قديماً أو الرصيد غير كافٍ")
    try:
        text = (response.json()["choices"][0]["message"]["content"] or "").strip()
    except (KeyError, IndexError, TypeError, ValueError):
        text = ""
    if not text:
        raise ValueError("رد فارغ من الخدمة")
    return text


def ai_request(key, system, prompt, provider="claude", history=None, model=None):
    turns = list(history or []) + [("user", prompt)]
    if provider in COMPAT:
        return compat_request(key, system, turns, provider, model)
    if provider == "gemini":
        try:
            response = httpx.post(
                GEMINI_URL.replace("gemini-flash-latest", model or "gemini-flash-latest"), timeout=60,
                headers={"x-goog-api-key": key, "content-type": "application/json"},
                json={"systemInstruction": {"parts": [{"text": system}]},
                      "contents": [{"role": "model" if r == "assistant" else "user",
                                    "parts": [{"text": t}]} for r, t in turns],
                      "generationConfig": {"maxOutputTokens": 1200}})
        except httpx.HTTPError:
            raise ValueError("تعذر الاتصال بالإنترنت")
        if response.status_code in (400, 401, 403):
            raise ValueError("المفتاح غير صحيح أو غير مسموح له")
        if response.status_code == 429:
            raise ValueError("تجاوزت حد الخطة المجانية، حاول بعد قليل")
        if response.status_code != 200:
            raise ValueError(f"رفضت الخدمة الطلب ({response.status_code})")
        return gemini_text(response.json())
    try:
        response = httpx.post(
            AI_URL, timeout=60,
            headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": model or AI_MODEL, "max_tokens": 1200, "system": system,
                  "messages": [{"role": r, "content": t} for r, t in turns]})
    except httpx.HTTPError:
        raise ValueError("تعذر الاتصال بالإنترنت")
    if response.status_code == 401:
        raise ValueError("المفتاح غير صحيح")
    if response.status_code == 429:
        raise ValueError("تجاوزت حد الطلبات، حاول بعد قليل")
    if response.status_code != 200:
        raise ValueError(f"رفضت الخدمة الطلب ({response.status_code}). تأكد من رصيد حسابك")
    return ai_text(response.json())


POST_STATUS = ("فكرة", "مجدول", "منشور")


def valid_date(text):
    """'' إن كان فارغاً، والتاريخ بصيغة YYYY-MM-DD، أو None إن كان خاطئاً."""
    text = (text or "").strip()
    if not text:
        return ""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return None


def sort_posts(posts):
    order = {"مجدول": 0, "فكرة": 1, "منشور": 2}
    return sorted(posts, key=lambda p: (order.get(p["status"], 1), p["date"] or "9999", -p["id"]))


def short(n):
    if n is None:
        return "—"
    for size, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if n >= size:
            return f"{n / size:.1f}{suffix}"
    return str(n)


def total(stats, metric):
    values = [d[metric] for d in stats.values() if metric in d]
    return sum(values) if values else None


def growth(history, today):
    """نسبة نمو المتابعين خلال 30 يوماً للمنصات الموجودة في الفترتين."""
    since = str(today - timedelta(days=30))
    days = sorted(d for d in history if d >= since)
    if len(days) < 2:
        return None
    first, last = history[days[0]], history[days[-1]]
    common = first.keys() & last.keys()
    base = sum(first[k] for k in common)
    return (sum(last[k] for k in common) - base) / base * 100 if base else None


def metric_texts(key, info):
    """أسماء الأرقام على مقاس المنصة: ستيم ألعاب وساعات، تويتش مشاهدين، ديسكورد أعضاء."""
    platform = base(key)
    pairs = []
    if info.get("followers") is not None:
        pairs.append((f"{info['followers']:,}",
                      "عضو" if platform == "discord" else "متابع"))
    if info.get("posts") is not None:
        pairs.append((f"{info['posts']:,}", "لعبة" if platform == "steam" else "منشور"))
    if info.get("views") is not None:
        if platform == "steam":
            pairs.append((f"{info['views']:,}", "ساعة لعب"))
        elif platform == "twitch":
            pairs.append((f"{info['views']:,}",
                          "مشاهد (مباشر)" if info.get("live") else "مشاهد (أوفلاين)"))
        elif platform == "discord":
            pairs.append((f"{info['views']:,}", "موجود دلوقتي"))
        else:
            pairs.append((f"{info['views']:,}", "مشاهدة"))
    if not pairs:
        return [ft.Text("—", size=12, color=MUTED)]
    return [ft.Text(f"{value} {label}", size=12 if index == 0 else 11,
                    weight=ft.FontWeight.BOLD if index == 0 else None,
                    color=None if index == 0 else MUTED)
            for index, (value, label) in enumerate(pairs)]



LINK = re.compile(r"https?://[^\s<>\"'\)\]]+")


def links_in(text):
    """كل الروابط في نص مساعد — بلا تكرار."""
    found = [link.rstrip(".,،)") for link in LINK.findall(text or "")]
    return list(dict.fromkeys(found))


LOGIN_URLS = {
    "tiktok": "https://www.tiktok.com/login",
    "youtube": "https://accounts.google.com/ServiceLogin?service=youtube",
    "instagram": "https://www.instagram.com/accounts/login/",
}
NO_READ = {"tiktok", "instagram"}


def main(page: ft.Page):
    page.title = "عداد المنصات"
    page.theme_mode = ft.ThemeMode.DARK
    page.rtl = True
    page.bgcolor = BG
    page.padding = 0

    accounts = secure.open_all(page.client_storage.get("accounts") or {})
    profiles = page.client_storage.get("profiles") or [{"id": "shared", "name": "عجائب البحر"}]

    def active_user():
        return page.client_storage.get("active_user") or "shared"

    def user_keys():
        who = active_user()
        return [k for k in order_keys(accounts)
                if (accounts.get(k) or {}).get("profile", "shared") == who]

    def u_stats():
        keys = set(user_keys())
        return {k: v for k, v in stats.items() if k in keys}

    def mine(items):
        who = active_user()
        return [p for p in items if (p.get("profile") or "shared") == who]

    def switch_user(who):
        page.client_storage.set("active_user", who)
        render()

    def add_user(name):
        who = "u" + str(int(datetime.now().timestamp()))
        profiles.append({"id": who, "name": name})
        page.client_storage.set("profiles", profiles)
        page.client_storage.set("active_user", who)
        notify(f"اتعمل مستخدم: {name}")
        render()

    def user_bar():
        return ft.Row([
            *[ft.ElevatedButton(item["name"], data=f"user-{item['id']}",
                                bgcolor=BLUE if item["id"] == active_user() else CARD,
                                color="#FFFFFF" if item["id"] == active_user() else None,
                                on_click=lambda e, w=item["id"]: switch_user(w))
              for item in profiles],
            ft.IconButton(ft.Icons.PERSON_ADD, data="user-add", tooltip="مستخدم جديد",
                          on_click=lambda e: user_dialog())], wrap=True, spacing=6)

    def user_dialog():
        field = ft.TextField(label="اسم المستخدم", data="user-name")

        def save(e):
            name = (field.value or "").strip()
            if not name:
                notify("اكتب الاسم")
                return
            page.close(dialog)
            add_user(name)

        dialog = ft.AlertDialog(
            bgcolor=CARD, title=ft.Text("مستخدم جديد", rtl=True),
            content=ft.Column([field], tight=True, width=300),
            actions=[ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                     ft.ElevatedButton("أضف", data="user-save", bgcolor=BLUE,
                                       color="#FFFFFF", on_click=save)])
        page.open(dialog)

    def drop_shared():
        """نسخة الكمبيوتر بقت لمستخدم واحد: ADHAM بس — بيانات عجائب البحر تتشال."""
        nonlocal posts
        gone = [k for k, v in accounts.items()
                if (v or {}).get("profile", "shared") != "adham"]
        for key in gone:
            accounts.pop(key, None)
            stats.pop(key, None)
            errors.pop(key, None)
        for day in list(history):
            entry = history.get(day) or {}
            if isinstance(entry, dict):
                for key in gone:
                    entry.pop(key, None)
        posts = [p for p in posts if (p.get("profile") or "shared") == "adham"]
        profiles[:] = [p for p in profiles if p.get("id") == "adham"] or [
            {"id": "adham", "name": "ADHAM"}]
        page.client_storage.set("profiles", profiles)
        page.client_storage.set("active_user", "adham")
        page.client_storage.set("posts", posts)
        page.client_storage.set("stats", stats)
        page.client_storage.set("history", history)
        store_accounts()

    def link_account(key):
        """يفتح صفحة تسجيل الدخول جوه المتصفح الداخلي — محمد يسجل بنفسه."""
        url = LOGIN_URLS.get(base(key))
        if not url:
            notify("المنصة دي مش مدعومة للربط بعد")
            return
        open_link(url)

    def seed_adham():
        """ملف ADHAM وحساباته التلاتة — مرة واحدة بس، بلا أي أسرار."""
        if any(item["id"] == "adham" for item in profiles):
            return
        profiles.append({"id": "adham", "name": "ADHAM"})
        page.client_storage.set("profiles", profiles)
        for platform, creds in (
                ("tiktok", {"user": "@a7d7hh"}),
                ("youtube", {"channel": "@A7D7H"}),
                ("instagram", {"user": "adham_mohamed411"})):
            accounts[platform + "#adham"] = {**creds, "label": "ADHAM", "profile": "adham"}
        store_accounts()

    def store_accounts():
        """يخزّن نسخة مشفّرة، والقيم في الذاكرة تفضل مقروءة."""
        page.client_storage.set("accounts", secure.seal_all(accounts))
    stats = page.client_storage.get("stats") or {}
    history = page.client_storage.get("history") or {}
    goals = page.client_storage.get("goals") or {}
    income = page.client_storage.get("income") or []
    posts = page.client_storage.get("posts") or []
    errors = {}
    for stale in [k for k, v in accounts.items() if not v.get("shared") and base(k) not in FETCHERS]:
        accounts.pop(stale)  # حسابات يدوية من إصدارات سابقة
        stats.pop(stale, None)
    hidden = page.client_storage.get("hidden") or []
    state = {"tab": 0, "popular": True, "query": "", "busy": False, "filter": "all", "detail": None, "view": None, "post_filter": "الكل",
             "ai": {"mode": "ideas", "text": "", "platform": "", "language": "العربية",
                    "kind": "صورة", "tool": "", "query": "", "price": "الكل",
                    "result": "", "error": "", "busy": False, "edit_key": False,
                    "image": {"busy": False, "error": "", "data": "", "url": "", "path": "",
                              "width": 0, "height": 0, "kb": 0, "prompt": "",
                              "note": "", "tried": [], "capped": "", "translated": "",
                              "size": 0}},
             "chat": [], "chat_busy": False, "home_all": False, "panel_days": 30,
             "pub": {"text": "", "sel": set(), "results": [], "busy": False, "media": "",
                     "when": ""},
             "browser": None, "nav_collapsed": False, "agent_seg": "agents",
             "plat_seg": "link",
             "updated": page.client_storage.get("updated")}
    mode = page.client_storage.get("mode") or ("shared" if accounts else None)
    if not SHARED_OPTION:
        mode = "own"
    state["mode"] = mode
    page.fonts = {"Tajawal": "/fonts/tajawal_regular.ttf"}
    page.theme = ft.Theme(font_family="Tajawal")
    desktop = page.platform in (ft.PagePlatform.WINDOWS, ft.PagePlatform.MACOS,
                                ft.PagePlatform.LINUX)
    if desktop:
        page.window.width, page.window.height = 480, 860
        page.window.min_width, page.window.min_height = 380, 600
        page.window.width, page.window.height = 1180, 820
        page.window.min_width = 700
    TAB = {"home": 0, "reports": 1, "index": 2, "content": 3, "settings": 4}
    body = ft.Column(expand=True, scroll=ft.ScrollMode.AUTO, spacing=12,
                     horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def notify(message):
        page.open(ft.SnackBar(ft.Text(message)))

    def box(content, **extra):
        return ft.Container(content=content, bgcolor=CARD, border_radius=18, padding=12,
                            border=ft.border.all(1, LINE), **extra)

    def badge(key, size=46):
        color, letters = plat(key)[3], plat(key)[4]
        return ft.Container(
            ft.Text(letters, weight=ft.FontWeight.BOLD, color="#FFFFFF", size=size * 0.34),
            width=size, height=size, border_radius=size * 0.3, bgcolor=color,
            alignment=ft.alignment.center, border=ft.border.all(1, "#55FFFFFF"))

    def title(text, icon):
        return ft.Row([ft.Icon(icon, color=CYAN),
                       ft.Text(text, size=17, weight=ft.FontWeight.BOLD)])

    def pairs(items):
        rows = []
        for i in range(0, len(items), 2):
            cells = [ft.Container(x, expand=1) for x in items[i:i + 2]]
            if len(cells) == 1:
                cells.append(ft.Container(expand=1))
            rows.append(ft.Row(cells, spacing=10))
        return rows

    def columns(items):
        count = 3 if desktop else 2
        rows = []
        for i in range(0, len(items), count):
            cells = [ft.Container(x, expand=1) for x in items[i:i + count]]
            cells += [ft.Container(expand=1) for _ in range(count - len(cells))]
            rows.append(ft.Row(cells, spacing=10))
        return rows

    # ---------- الربط والتحديث ----------
    def refresh(e=None):
        if state["busy"]:
            return
        state["busy"] = True
        render()

        def work():
            try:
                if state["mode"] == "shared":
                    try:
                        merge_shared(load_shared(), accounts, stats, history, errors, hidden)
                        store_accounts()
                    except (ValueError, KeyError, TypeError, AttributeError):
                        notify("تعذر تحميل أرقام عجائب البحر")
                for key, creds in list(accounts.items()):
                    if creds.get("shared"):
                        continue
                    try:
                        stats[key] = FETCHERS[base(key)](creds)
                        errors.pop(key, None)
                    except ValueError as error:
                        errors[key] = panels.read_error(base(key), str(error))
                    except (KeyError, TypeError):
                        errors[key] = "رد غير متوقع من المنصة"
                today = {k: d["followers"] for k, d in stats.items()
                         if "followers" in d and k not in errors
                         and not accounts.get(k, {}).get("shared")}
                if today:
                    history.setdefault(str(date.today()), {}).update(today)
                    for old in sorted(history)[:-60]:
                        del history[old]
                page.client_storage.set("stats", stats)
                page.client_storage.set("history", history)
                state["updated"] = f"{datetime.now():%Y-%m-%d %H:%M}"
                page.client_storage.set("updated", state["updated"])
            finally:
                state["busy"] = False
                render()

        page.run_thread(work)

    def connect(key):
        if base(key) not in FIELDS:
            return
        saved = accounts.get(key, {})
        inputs = {
            name: ft.TextField(label=label, value=saved.get(name, ""),
                               password=name in SECRET_FIELDS,
                               can_reveal_password=name in SECRET_FIELDS)
            for name, label in FIELDS[base(key)]
        }
        inputs["label"] = ft.TextField(label="تسمية الحساب (اختيارية)", value=saved.get("label", ""))

        def save(e):
            creds = {name: (field.value or "").strip() for name, field in inputs.items()}
            optional = {("youtube", "key"), ("twitch", "user")}
            if not all(v for n, v in creds.items()
                       if n not in ("label", "manual") and (base(key), n) not in optional):
                notify("أكمل كل الحقول")
                return
            accounts[key] = {**creds, "profile": active_user()}
            store_accounts()
            page.close(dialog)
            refresh()

        def unlink(e):
            if accounts.get(key, {}).get("shared"):
                hidden.append(key)
                page.client_storage.set("hidden", hidden)
            for data in (accounts, stats, errors, *history.values()):
                data.pop(key, None)
            for name, data in (("accounts", accounts), ("stats", stats), ("history", history)):
                page.client_storage.set(name, data)
            page.close(dialog)
            render()

        actions = [ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                   ft.ElevatedButton("حفظ وربط", bgcolor=BLUE, color="#FFFFFF", on_click=save)]
        if key in accounts:
            actions.insert(0, ft.TextButton("فصل الحساب", on_click=unlink))
        dialog = ft.AlertDialog(
            bgcolor=CARD,
            title=ft.Text(f"ربط {account_name(key, saved, True)}", rtl=True),
            content=ft.Column(list(inputs.values()) + (
                [ft.Text("قراءة تجريبية من الصفحة العامة: تنجح مع بعض المنصات فقط. "
                         "إن فشلت فاكتب العدد يدوياً.", size=11, color=MUTED)]
                if base(key) not in RELIABLE else []) + ([ft.TextButton(
                "فتح صفحة استخراج المفتاح", icon=ft.Icons.OPEN_IN_NEW,
                on_click=lambda e: page.launch_url(HELP[base(key)]))] if base(key) in HELP else []),
                tight=True, rtl=True),
            actions=actions)
        page.open(dialog)

    def choose(mode):
        state["mode"] = mode
        state["tab"], state["detail"] = 0, None
        page.client_storage.set("mode", mode)
        if mode == "own":
            for key in [k for k, v in accounts.items() if v.get("shared")]:
                for data in (accounts, stats, errors, *history.values()):
                    data.pop(key, None)
        else:
            hidden.clear()
            page.client_storage.remove("hidden")
        for name, data in (("accounts", accounts), ("stats", stats), ("history", history)):
            page.client_storage.set(name, data)
        nav.visible = True
        nav.selected_index = 0
        render()
        refresh()

    # ---------- الشاشات ----------
    def welcome():
        def option(mode, icon, head, about):
            return box(ft.Column([
                ft.Icon(icon, size=44, color=CYAN),
                ft.Text(head, size=20, weight=ft.FontWeight.BOLD),
                ft.Text(about, color=MUTED, text_align=ft.TextAlign.CENTER),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                on_click=lambda e: choose(mode))

        return [
            ft.Container(height=30),
            ft.Image(src="/icon.png", width=110, height=110, border_radius=24),
            ft.Text("عداد المنصات", size=28, weight=ft.FontWeight.BOLD,
                    text_align=ft.TextAlign.CENTER),
            ft.Text("ماذا تريد أن تتابع؟", color=MUTED, text_align=ft.TextAlign.CENTER),
            option("own", ft.Icons.PERSON, "حساباتي أنا", "ابدأ فارغاً واربط حساباتك"),
            option("shared", ft.Icons.WAVES, "عجائب البحر", "أرقام الصفحة تتحدث تلقائياً"),
        ]

    def metric_card(metric, label, icon, colors):
        change = growth(history, date.today()) if metric == "followers" else None
        sources = list(dict.fromkeys(plat(k)[1] for k in user_keys()
                                      if metric in stats.get(k, {})))
        value = total(u_stats(), metric)
        nk = metric == "comments" and value is None
        if nk:
            note = "مفتاح YouTube API"
        elif change is not None:
            note = f"{change:+.1f}% خلال 30 يوم"
        elif metric == "followers":
            note = "مجموع المتابعين"
        elif sources:
            note = "من " + "، ".join(sources[:2]) + ("…" if len(sources) > 2 else "")
        else:
            note = "غير متاحة"
        return ft.Container(
            ft.Column([
                ft.Container(ft.Icon(icon, color="#FFFFFF", size=18), bgcolor="#33FFFFFF",
                             border_radius=9, padding=6),
                ft.Text("محتاج مفتاح" if nk else ("—" if value is None else f"{value:,}"),
                        size=13 if nk else 23, weight=ft.FontWeight.BOLD, max_lines=1),
                ft.Text(label, size=13),
                ft.Container(ft.Text(note, size=10, max_lines=1,
                                     overflow=ft.TextOverflow.ELLIPSIS),
                             bgcolor="#33000000", border_radius=10,
                             padding=ft.padding.symmetric(4, 10)),
            ], spacing=4),
            height=128, border_radius=18, padding=12, border=ft.border.all(1, "#44FFFFFF"),
            gradient=ft.LinearGradient(begin=ft.alignment.top_right,
                                       end=ft.alignment.bottom_left, colors=colors[::-1]))

    def comparison():
        values = sorted(((stats[k]["followers"], k) for k in accounts
                         if "followers" in stats.get(k, {})), reverse=True)[:5]
        if not values:
            return ft.Text("لا توجد أرقام للمقارنة بعد", color=MUTED)
        top = max(values[0][0], 1)
        return ft.Row([
            ft.Column([
                ft.Text(f"{value:,}", size=11),
                ft.Container(width=24, height=max(8, 110 * value / top), border_radius=8,
                             bgcolor=line_color(k)),
                ft.Text(account_name(k, accounts.get(k)), size=10, color=MUTED),
            ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.END, height=160)
            for value, k in values
        ], alignment=ft.MainAxisAlignment.SPACE_AROUND)

    def dot_badge(key, size=46):
        problem = key in errors
        return ft.Stack([
            badge(key, size),
            ft.Container(
                ft.Icon(ft.Icons.PRIORITY_HIGH if problem else ft.Icons.CHECK,
                        size=11, color="#FFFFFF"),
                width=16, height=16, border_radius=8, alignment=ft.alignment.center,
                bgcolor="#E58A00" if problem else "#10A86C", left=0, bottom=0),
        ], width=size, height=size)

    def chart(keys=None, days_back=30):
        since = str(date.today() - timedelta(days=days_back))
        days = sorted(d for d in history if d >= since)
        if len(days) < 2:
            return ft.Container(
                ft.Text("يظهر الرسم بعد تسجيل أرقام يومين مختلفين", color=MUTED),
                height=90, alignment=ft.alignment.center)
        start = date.fromisoformat(days[0])
        series, legend = [], []
        for key in keys or user_keys():
            points = [ft.LineChartDataPoint((date.fromisoformat(d) - start).days, history[d][key])
                      for d in days if key in history[d]]
            if points:
                color = line_color(key)
                series.append(ft.LineChartData(data_points=points, color=color,
                                               stroke_width=3, curved=True, point=True))
                legend.append(ft.Row([ft.Container(width=10, height=10, bgcolor=color,
                                                   border_radius=5),
                                      ft.Text(account_name(key, accounts.get(key)), size=11)],
                                     tight=True, spacing=4))
        axis = ft.ChartAxis(labels_size=26, labels=[
            ft.ChartAxisLabel(value=(date.fromisoformat(d) - start).days,
                              label=ft.Text(d[5:], size=10, color=MUTED))
            for d in (days[0], days[-1])])
        return ft.Column([
            ft.LineChart(data_series=series, height=180, min_y=0, bottom_axis=axis,
                         left_axis=ft.ChartAxis(labels_size=34)),
            ft.Row(legend, wrap=True, spacing=12),
        ])

    def home_classic():
        linked = user_keys()
        if not linked:
            status = "اربط حسابك الأول من الفهرس"
        elif state["busy"]:
            status = "جاري التحديث..."
        else:
            status = f"الأرقام متزامنة · {len(linked)} منصات"
        circles = [ft.Container(dot_badge(k), on_click=lambda e, k=k: show(k)) for k in linked]
        circles.append(ft.IconButton(ft.Icons.ADD, bgcolor=CARD, on_click=lambda e: go(TAB["index"])))
        cards = {m[0]: metric_card(*m) for m in METRICS}
        items = [
            ft.Row([
                ft.Icon(ft.Icons.BAR_CHART, color=CYAN, size=34),
                ft.Column([ft.Text("عداد المنصات", size=24, weight=ft.FontWeight.BOLD),
                           ft.Text("عجائب البحر" if state["mode"] == "shared"
                                   else "Social Counter", size=12, color=MUTED)],
                          spacing=0, expand=True),
                ft.IconButton(ft.Icons.REFRESH, on_click=refresh),
            ]),
            ft.Container(
                ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE, color=GREEN, size=30),
                        ft.Column([ft.Text(status, weight=ft.FontWeight.BOLD),
                                   ft.Text(f"آخر تحديث: {state['updated'] or '—'}",
                                           size=11, color=MUTED)],
                                  spacing=0, expand=True)]),
                bgcolor="#0C3540", border=ft.border.all(1, "#1C8C68"),
                border_radius=22, padding=12),
            ft.Row(circles, scroll=ft.ScrollMode.AUTO),
            *pairs([cards["views"], cards["followers"], cards["likes"], cards["comments"]]),
        ]
        shown = linked if state["home_all"] else linked[:6]
        items.append(ft.Row([
            title("تفاصيل المنصات", ft.Icons.GRID_VIEW),
            ft.Row([
                ft.TextButton("عرض الكل" if not state["home_all"] else "عرض أقل",
                              data="home-all", on_click=toggle_home_all)
                if len(linked) > 6 else ft.Container(),
                ft.IconButton(ft.Icons.ADD, bgcolor=CARD, data="home-add",
                              on_click=lambda e: go(TAB["index"]))], spacing=0),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN))
        if shown:
            items += columns([detail_card(k) for k in shown])
        items.append(box(ft.Column([
            title("مساعدك الذكي", ft.Icons.SMART_TOY),
            ft.Text("اسأل عن أرقامك واحصل على خطة ومنشورات جاهزة.", size=12, color=MUTED),
            ft.Row([
                ft.ElevatedButton("اسأل مساعدك", icon=ft.Icons.CHAT, data="home-assistant",
                                  bgcolor=PURPLE, color="#FFFFFF", on_click=lambda e: open_assistant()),
                ft.ElevatedButton("انشر", icon=ft.Icons.SEND, data="home-publish",
                                  bgcolor=BLUE, color="#FFFFFF", on_click=lambda e: open_publish()),
                ft.ElevatedButton("أفكار منشورات", data="home-ideas", bgcolor=CARD,
                                  color="#FFFFFF", on_click=lambda e: open_ai("ideas")),
                ft.ElevatedButton("أدوات الذكاء", data="home-tools", bgcolor=CARD,
                                  color="#FFFFFF", on_click=lambda e: open_ai("tools")),
            ], wrap=True)])))
        stale = [account_name(k, accounts.get(k), True) for k in linked if k in errors]
        if stale:
            items.append(box(ft.Row([
                ft.Icon(ft.Icons.INFO, color="#FFB020", size=18),
                ft.Text("غير مباشر: " + " · ".join(stale), size=12, color="#FFB020",
                        expand=True)])))
        posts = total(u_stats(), "posts")
        if posts is not None:
            items.append(box(ft.Row([title("إجمالي المنشورات", ft.Icons.ARTICLE),
                                     ft.Text(f"{posts:,}", size=20, weight=ft.FontWeight.BOLD)],
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN)))
        items += [
            box(ft.Column([title("أداء المنصات", ft.Icons.BAR_CHART),
                           ft.Text("المتابعون لكل منصة، آخر 30 يوم", size=11, color=MUTED),
                           chart()])),
            box(ft.Column([title("مقارنة المنصات", ft.Icons.BAR_CHART), comparison(),
                           ft.ElevatedButton("التقرير الكامل", bgcolor=LINE, color=CYAN,
                                             on_click=lambda e: go(TAB["reports"]))],
                          horizontal_alignment=ft.CrossAxisAlignment.STRETCH)),
        ]
        return items

    def reports():
        items = [ft.Row([
            title("التقارير", ft.Icons.BAR_CHART),
            ft.ElevatedButton("الدخل", icon=ft.Icons.PAYMENTS, data="income",
                              on_click=lambda e: open_income())],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN)]
        summary_lines = weekly_summary(accounts, stats, history)
        if summary_lines:
            items.append(box(ft.Column([title("ملخص الأسبوع", ft.Icons.INSIGHTS)]
                                       + [ft.Text(line) for line in summary_lines])))
        for key in user_keys():
            data = stats.get(key, {})
            lines = [ft.Row([badge(key, 36),
                             ft.Text(account_name(key, accounts[key], True), size=16)])]
            lines += [ft.Text(f"{label}: {data[m]:,}") for m, label, *_ in METRICS if m in data]
            if key in errors:
                lines.append(ft.Text(errors[key], color="#FF6B7A"))
            items.append(box(ft.Column(lines), on_click=lambda e, k=key: show(k)))
        if not accounts:
            items.append(ft.Text("لا توجد حسابات مرتبطة بعد", color=MUTED))
        else:
            text = report_text(accounts, stats, history)

            def copy(e):
                page.set_clipboard(text)
                notify("تم نسخ التقرير")

            items.append(ft.Row([
                ft.ElevatedButton("نسخ التقرير", icon=ft.Icons.COPY, on_click=copy),
                ft.ElevatedButton("واتساب", icon=ft.Icons.SHARE, on_click=lambda e:
                                  page.launch_url("https://wa.me/?text=" + quote(text))),
            ]))
            links = links_text(accounts, stats)
            if links:
                def copy_links(e):
                    page.set_clipboard(links)
                    notify("تم نسخ روابط حساباتك")

                items.append(ft.ElevatedButton("نسخ روابط حساباتي", icon=ft.Icons.LINK,
                                               on_click=copy_links))
            items.append(ft.Text("إعجابات وتعليقات يوتيوب لآخر 50 فيديو، "
                                 "وانستجرام لآخر 50 منشور", size=11, color=MUTED))
        return items

    def detail():
        key = state["detail"]
        data = stats.get(key, {})
        value = data.get("followers")
        change = daily_change(history, key)
        items = [
            ft.Row([ft.IconButton(ft.Icons.ARROW_BACK, on_click=lambda e: go(state["tab"])),
                    badge(key), ft.Text(account_name(key, accounts.get(key), True), size=22,
                                       weight=ft.FontWeight.BOLD)]),
            box(ft.Column([ft.Text(f"{label}: {data[m]:,}")
                           for m, label, *_ in METRICS if m in data]
                          + [ft.Text("التغير منذ آخر يوم مسجل: "
                                     + ("—" if change is None else f"{change:+,}"), color=GREEN)])),
        ]
        if key in errors:
            items.append(ft.Text(errors[key], color="#FFB020"))
        items.append(box(chart([key])))

        field = ft.TextField(label="هدف المتابعين", value=str(goals.get(key, "")),
                             keyboard_type=ft.KeyboardType.NUMBER)

        def save_goal(e):
            text = (field.value or "").strip()
            if text and (not text.isdecimal() or int(text) == 0):
                notify("اكتب رقماً أكبر من صفر")
                return
            if text:
                goals[key] = int(text)
            else:
                goals.pop(key, None)
            page.client_storage.set("goals", goals)
            render()

        goal = [field, ft.ElevatedButton("حفظ الهدف", on_click=save_goal)]
        if key in goals and value is not None:
            goal += [ft.ProgressBar(value=min(value / goals[key], 1), color=GREEN),
                     ft.Text(f"{value:,} من {goals[key]:,}")]
        items.append(box(ft.Column(goal)))
        link = account_link(key, accounts.get(key, {}), data)
        if link:
            items.append(ft.ElevatedButton("فتح الحساب", icon=ft.Icons.OPEN_IN_NEW,
                                           on_click=lambda e: page.launch_url(link)))
        items.extend(panel("session_panel")(key, stats, errors))
        items.append(ft.TextButton("تعديل الربط", on_click=lambda e: connect(key)))
        return items

    def open_income():
        state["view"] = "income"
        render()

    def income_view():
        month = f"{date.today():%Y-%m}"
        this_month = [x for x in income if x["date"].startswith(month)]
        by_source = {}
        for item in this_month:
            by_source[item["source"]] = by_source.get(item["source"], 0) + item["amount"]
        amount = ft.TextField(label="المبلغ", keyboard_type=ft.KeyboardType.NUMBER, expand=1)
        source = ft.TextField(label="المصدر (يوتيوب، راعٍ...)", expand=2)

        def add(e):
            value = parse_amount(amount.value)
            if value is None:
                notify("اكتب مبلغاً أكبر من صفر")
                return
            income.append({"date": str(date.today()), "amount": value,
                           "source": (source.value or "").strip() or "أخرى"})
            page.client_storage.set("income", income)
            render()

        def remove(item):
            income.remove(item)
            page.client_storage.set("income", income)
            render()

        def back(e):
            state["view"] = None
            render()

        rows = [
            ft.Row([ft.Text(f"{x['date']} · {x['source']}", expand=True),
                    ft.Text(f"{x['amount']:,.2f}", weight=ft.FontWeight.BOLD),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=18,
                                  on_click=lambda e, x=x: remove(x))])
            for x in reversed(income[-20:])
        ]
        return [
            ft.Row([ft.IconButton(ft.Icons.ARROW_BACK, on_click=back),
                    title("متتبع الدخل", ft.Icons.PAYMENTS)]),
            box(ft.Column([
                ft.Text(f"إجمالي هذا الشهر: {sum(by_source.values()):,.2f}", size=20,
                        weight=ft.FontWeight.BOLD, color=GREEN)]
                + [ft.Text(f"{name}: {value:,.2f}") for name, value in
                   sorted(by_source.items(), key=lambda p: -p[1])])),
            box(ft.Column([ft.Row([amount, source]),
                           ft.ElevatedButton("إضافة", icon=ft.Icons.ADD, bgcolor=BLUE,
                                             color="#FFFFFF", on_click=add)])),
            *(rows or [ft.Text("لا توجد إدخالات بعد. أرقامك تبقى على هاتفك فقط.", color=MUTED)]),
        ]

    def save_posts():
        page.client_storage.set("posts", posts)
        render()

    def edit_post(post):
        bases = list(dict.fromkeys(base(k) for k in user_keys()))
        if post and post["platform"] and post["platform"] not in bases:
            bases.append(post["platform"])
        title_field = ft.TextField(label="العنوان", value=post["title"] if post else "")
        text_field = ft.TextField(label="النص أو فكرة الفيديو", multiline=True, min_lines=3,
                                  max_lines=6, value=post["text"] if post else "")
        platform = ft.Dropdown(
            label="المنصة", value=post["platform"] if post else "",
            options=[ft.dropdown.Option(key="", text="بدون منصة")]
            + [ft.dropdown.Option(key=b, text=ALL[b][1]) for b in bases])
        when = ft.TextField(label="موعد النشر YYYY-MM-DD (اختياري)",
                            value=post["date"] if post else "")
        status = ft.Dropdown(label="الحالة", value=post["status"] if post else "فكرة",
                             options=[ft.dropdown.Option(s) for s in POST_STATUS])

        def save(e):
            planned = valid_date(when.value)
            if not (title_field.value or "").strip():
                notify("اكتب العنوان")
                return
            if planned is None:
                notify("التاريخ بصيغة 2026-12-31")
                return
            fields = {"title": title_field.value.strip(), "text": (text_field.value or "").strip(),
                      "platform": platform.value or "", "date": planned,
                      "status": status.value or "فكرة"}
            if post:
                post.update(fields)
            else:
                posts.append({"id": max((p["id"] for p in posts), default=0) + 1,
                              "profile": active_user(), **fields})
            page.close(dialog)
            save_posts()

        dialog = ft.AlertDialog(
            bgcolor=CARD, title=ft.Text("تعديل المنشور" if post else "منشور جديد", rtl=True),
            content=ft.Column([title_field, text_field, platform, when, status],
                              tight=True, scroll=ft.ScrollMode.AUTO, rtl=True),
            actions=[ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                     ft.ElevatedButton("حفظ", bgcolor=BLUE, color="#FFFFFF", on_click=save)])
        page.open(dialog)

    def delete_post(post):
        def confirm(e):
            posts.remove(post)
            page.close(dialog)
            save_posts()

        dialog = ft.AlertDialog(
            bgcolor=CARD, title=ft.Text("حذف المنشور؟", rtl=True),
            content=ft.Text(post["title"], rtl=True),
            actions=[ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                     ft.ElevatedButton("حذف", bgcolor="#B3261E", color="#FFFFFF",
                                       on_click=confirm)])
        page.open(dialog)

    def publish_post(post):
        post["status"] = "منشور"
        save_posts()

    def copy_post(post):
        page.set_clipboard(f"{post['title']}\n\n{post['text']}".strip())
        notify("تم نسخ النص")

    def model_of(provider):
        return (page.client_storage.get(f"ai_model_{provider}") or "").strip() or None

    def toggle_home_all(e):
        state["home_all"] = not state["home_all"]
        render()

    def detail_card(key):
        info = stats.get(key, {})
        creds = accounts.get(key) or {}
        handle = info.get("handle") or creds.get("username") or ""
        if handle and not handle.startswith("@"):
            handle = "@" + handle
        source = "عجائب البحر" if state["mode"] == "shared" else "حسابي"
        rows = [
            ft.Row([badge(key, 34),
                    ft.Column([ft.Text(account_name(key, creds, True), size=13,
                                       weight=ft.FontWeight.BOLD, max_lines=1,
                                       overflow=ft.TextOverflow.ELLIPSIS),
                               ft.Text(handle, size=11, color=CYAN, max_lines=1)],
                              spacing=0, expand=True)], spacing=8),
            ft.Text(source, size=10, color=MUTED),
            ft.Row(metric_texts(key, info), alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                   wrap=True),
        ]
        if base(key) in NO_READ and info.get("followers") is None:
            rows.append(ft.Text("المنصة مش بتسمح بالقراءة من غير تطبيق مطوّر — "
                                "سجّل دخولك وافتحها من المتصفح", size=10, color="#FFB020"))
        elif key in errors:
            rows.append(ft.Text("غير مباشر · آخر قراءة معروفة", size=10, color="#FFB020"))
        if base(key) in LOGIN_URLS and info.get("followers") is None:
            rows.append(ft.TextButton("ربط الحساب من المتصفح", data=f"login-{key}",
                                      on_click=lambda e, k=key: link_account(k)))
        return ft.Container(box(ft.Column(rows, spacing=4)), on_click=lambda e: show(key))

    def assistant_system():
        numbers = report_text(accounts, stats, history) + "\n" + "\n".join(
            weekly_summary(accounts, stats, history))
        return (AI_SYSTEM + " أنت المساعد الشخصي لصاحب الحسابات، وتجيب بالعربية بإيجاز. "
                "هذه أرقامه الحالية، ولا تخترع أرقاماً غير موجودة فيها:\n" + numbers)

    def pub_creds(key):
        return page.client_storage.get(f"pub_{key}") or {}

    def open_publish():
        state["view"] = "publish"
        render()

    def publishers():
        """الإضافات المدمجة + الخارجية المحفوظة (الوصفية فقط)."""
        found = dict(PUBLISHERS)
        for spec in page.client_storage.get("custom_plugins") or []:
            try:
                plugin = JsonPlugin(parse_spec(json.dumps(spec)))
            except (PublishError, KeyError, TypeError):
                continue
            found[plugin.key] = plugin
        off = set(page.client_storage.get("plugin_off") or [])
        return {k: v for k, v in found.items() if k not in off}

    def setup_plugin(key):
        plugin = publishers()[key]
        saved = pub_creds(key)
        inputs = {name: ft.TextField(label=label, password=secret, can_reveal_password=secret,
                                     value=saved.get(name, ""), data=f"pub-field-{name}")
                  for name, label, secret in plugin.fields}

        def save(e):
            page.client_storage.set(f"pub_{key}", {n: (f.value or "").strip()
                                                   for n, f in inputs.items()})
            page.close(dialog)
            render()

        dialog = ft.AlertDialog(
            bgcolor=CARD, title=ft.Text(f"إعداد {plugin.name}", rtl=True),
            content=ft.Column([ft.Text(plugin.help + " يُحفظ على جهازك دون تشفير.",
                                       size=12, rtl=True), *inputs.values()],
                              tight=True, width=380, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                     ft.ElevatedButton("حفظ", data="pub-save", bgcolor=BLUE,
                                       color="#FFFFFF", on_click=save)])
        page.open(dialog)

    def open_plugins():
        state["view"] = "plugins"
        render()

    def remove_plugin(key):
        specs = page.client_storage.get("custom_plugins") or []
        page.client_storage.set("custom_plugins", [x for x in specs if plugin_key(x) != key])
        page.client_storage.remove(f"pub_{key}")
        state["pub"]["sel"].discard(key)
        render()

    def confirm_plugin(spec):
        def save(e):
            specs = [x for x in (page.client_storage.get("custom_plugins") or [])
                     if plugin_key(x) != plugin_key(spec)]
            page.client_storage.set("custom_plugins", [*specs, spec])
            page.close(dialog)
            render()
            notify("أُضيفت الإضافة، اضغط الترس لإدخال بياناتها")

        dialog = ft.AlertDialog(
            bgcolor=CARD, title=ft.Text("تأكيد إضافة إضافة خارجية", rtl=True),
            content=ft.Column([
                ft.Text(spec["name"], weight=ft.FontWeight.BOLD, rtl=True),
                *[ft.Text(line, size=12, rtl=True) for line in plugin_describe(spec)],
                ft.Text("لا تضف إلا ما تثق بمصدره: ما تكتبه من نص وبيانات سيُرسل إلى الجهة "
                        "المذكورة أعلاه. الإضافة لا تنفذ أي كود.", size=12, color="#FFB020",
                        rtl=True)], tight=True, width=380, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                     ft.ElevatedButton("أوافق وأضيف", data="plug-confirm", bgcolor="#14503F",
                                       color="#FFFFFF", on_click=save)])
        page.open(dialog)

    def add_plugin_dialog():
        field = ft.TextField(multiline=True, min_lines=8, max_lines=14, text_size=12,
                             hint_text="الصق وصف الإضافة (JSON) هنا", data="plug-json")
        error = ft.Text("", size=12, color="#FF6B7A", rtl=True)

        def fill_template(e):
            field.value = json.dumps(PLUGIN_TEMPLATE, ensure_ascii=False, indent=2)
            page.update()

        def check(e):
            try:
                spec = parse_spec(field.value or "")
            except PublishError as problem:
                error.value = str(problem)
                page.update()
                return
            page.close(dialog)
            confirm_plugin(spec)

        dialog = ft.AlertDialog(
            bgcolor=CARD, title=ft.Text("إضافة إضافة", rtl=True),
            content=ft.Column([
                ft.Text("إضافة وصفية بصيغة JSON تصف طلب نشر واحداً. لا تنفذ أي كود، وتُعرض "
                        "عليك الجهة قبل الحفظ.", size=12, rtl=True),
                ft.TextButton("قالب جاهز", icon=ft.Icons.DESCRIPTION, data="plug-template",
                              on_click=fill_template), field, error],
                tight=True, width=420, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                     ft.ElevatedButton("متابعة", data="plug-check", bgcolor=BLUE,
                                       color="#FFFFFF", on_click=check)])
        page.open(dialog)

    def plugins_view(overlay=True):
        pubs = publishers()
        rows = []
        for key, plugin in pubs.items():
            external = key.startswith("custom_")
            if plugin.kind == "api":
                status = "جاهزة" if plugin.ready(pub_creds(key)) else "تحتاج إعداداً"
                kind = "نشر مباشر"
            else:
                status, kind = "بلا إعداد", "فتح صفحة النشر"
            badge = api_badge(key)
            rows.append(box(ft.Row([
                ft.Column([ft.Text(plugin.name, weight=ft.FontWeight.BOLD),
                           ft.Text(f"{kind} · {status}" + (" · خارجية" if external else ""),
                                   size=11, color=MUTED)], spacing=0, expand=True),
                *([ft.Column([ft.Text(badge[0], size=11, color=badge[1],
                                      weight=ft.FontWeight.BOLD),
                              *([ft.Text(badge[2], size=10, color=MUTED)] if badge[2] else [])],
                             spacing=0, horizontal_alignment=ft.CrossAxisAlignment.END)]
                  if badge else []),
                *([ft.IconButton(ft.Icons.SETTINGS, data=f"plug-setup-{key}",
                                 on_click=lambda e, k=key: setup_plugin(k))]
                  if plugin.kind == "api" else []),
                *([ft.IconButton(ft.Icons.DELETE, data=f"plug-del-{key}",
                                 on_click=lambda e, k=key: remove_plugin(k))]
                  if external else [])])))

        def back(e):
            state["view"] = None
            render()

        return [
            ft.Row([*([ft.IconButton(ft.Icons.ARROW_BACK, on_click=back)] if overlay else []),
                    title("الإضافات", ft.Icons.EXTENSION), ft.Container(expand=True),
                    *([ft.TextButton("حالة المنصات من السيرفر", data="plug-api",
                                     on_click=lambda e: api_load("plugins"))]
                      if api_on() else []),
                    ft.ElevatedButton("إضافة إضافة", icon=ft.Icons.ADD, data="plug-add",
                                      bgcolor=BLUE, color="#FFFFFF",
                                      on_click=lambda e: add_plugin_dialog())]),
            ft.Text("إضافات النشر المدمجة، ويمكنك إضافة إضافة خارجية وصفية.", size=12,
                    color=MUTED),
            *rows]

    def publish_view():
        pub = state["pub"]
        pubs = publishers()

        def back(e):
            state["view"] = None
            render()

        def set_text(e):
            pub["text"] = e.control.value or ""

        def set_media(e):
            pub["media"] = e.control.value or ""

        def toggle(key, value):
            (pub["sel"].add if value else pub["sel"].discard)(key)

        def select(everything):
            pub["sel"] = set(pubs) if everything else set()
            render()

        def improve(e):
            provider = page.client_storage.get("ai_provider") or (
                "claude" if page.client_storage.get("ai_key") else "gemini")
            key = page.client_storage.get(KEY_NAME[provider]) or (
                "local" if provider == "ollama" else None)
            if not key:
                notify("أعدّ مفتاح المساعد أولاً من الذكاء")
                return
            if not pub["text"].strip() or pub["busy"]:
                return
            pub["busy"] = True
            render()

            def work():
                try:
                    pub["text"] = ai_request(
                        key, AI_SYSTEM,
                        "حسّن هذا المنشور بالعربية ليكون أوضح وأجذب، دون إضافة أرقام أو وعود "
                        "غير موجودة، وأعد النص وحده:\n" + pub["text"],
                        provider, model=model_of(provider))
                except ValueError as error:
                    notify(str(error))
                finally:
                    pub["busy"] = False
                    render()

            page.run_thread(work)

        def run():
            text, results, done = pub["text"].strip(), [], []
            if api_on():
                try:
                    media = [x.strip() for x in pub["media"].split(",") if x.strip()]
                    data = api_client.create_post(
                        api_base(), text, media, scheduled_for=pub["when"].strip(),
                        platforms=[base(k) for k in pubs if k in pub["sel"]],
                        token=api_state()["token"])
                    for item in (data.get("results") or []):
                        ok = item.get("ok")
                        if ok is None:
                            ok = (item.get("status") or "") not in ("failed", "error")
                        message = item.get("message") or item.get("status") or ""
                        if item.get("adaptation"):
                            message += " · " + str(item["adaptation"])
                        results.append((item.get("platform") or "منصة", ok, message))
                    if not results:
                        results.append((f"الباك اند: {data.get('status', 'scheduled')}", True,
                                        f"رقم {data.get('id', '—')}"))
                except (api_client.ApiError, ValueError) as error:
                    results.append(("الباك اند", False, str(error)))
                pub["results"], pub["busy"] = results, False
                render()
                return
            for key in [k for k in pubs if k in pub["sel"]]:
                plugin = pubs[key]
                try:
                    plugin.check(text)
                    if plugin.kind == "share":
                        page.launch_url(plugin.share_url(text))
                        message = "فُتحت صفحة النشر، اضغط «نشر» هناك"
                    elif not plugin.ready(pub_creds(key)):
                        raise PublishError("يحتاج إعداداً أولاً (زر الترس)")
                    elif plugin.media and not pub["media"].strip():
                        raise PublishError("يحتاج رابط " + (
                            "صورة" if plugin.media == "image" else "فيديو") + " عاماً")
                    else:
                        message = plugin.publish(pub_creds(key), text, pub["media"].strip())
                    results.append((plugin.name, True, message))
                    done.append(plugin.name)
                except PublishError as error:
                    results.append((plugin.name, False, str(error)))
                except Exception:
                    results.append((plugin.name, False, "خطأ غير متوقع"))
            if done:
                log = page.client_storage.get("pub_log") or []
                log.append({"time": datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "text": text[:80], "to": done})
                page.client_storage.set("pub_log", log[-50:])
            pub["results"], pub["busy"] = results, False
            render()

        def confirm(e):
            if pub["busy"]:
                return
            if not pub["text"].strip():
                notify("اكتب المنشور أولاً")
                return
            if not pub["sel"]:
                notify("اختر منصة واحدة على الأقل")
                return
            names = "، ".join(pubs[k].name for k in pubs if k in pub["sel"])

            def go_now(e):
                page.close(dialog)
                pub["busy"], pub["results"] = True, []
                render()
                page.run_thread(run)

            dialog = ft.AlertDialog(
                bgcolor=CARD, title=ft.Text("تأكيد النشر", rtl=True),
                content=ft.Column([
                    ft.Text(f"سيُنشر على: {names}", rtl=True, weight=ft.FontWeight.BOLD),
                    ft.Text("النشر علني ولا يمكن سحبه من هنا.", rtl=True, size=12,
                            color="#FFB020"),
                    ft.Text(pub["text"].strip(), rtl=True, selectable=True)],
                    tight=True, width=380),
                actions=[ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                         ft.ElevatedButton("انشر الآن", data="pub-confirm", bgcolor="#14503F",
                                           color="#FFFFFF", on_click=go_now)])
            page.open(dialog)

        rows = []
        for key, plugin in pubs.items():
            if plugin.kind == "share":
                note = "يفتح صفحة النشر لتضغط أنت"
            elif plugin.media and not pub["media"].strip():
                note = "يحتاج رابط " + ("صورة" if plugin.media == "image" else "فيديو")
            else:
                note = "جاهز" if plugin.ready(pub_creds(key)) else "يحتاج إعداداً"
            rows.append(ft.Row([
                ft.Checkbox(label=plugin.name, value=key in pub["sel"], data=f"pub-{key}",
                            on_change=lambda e, k=key: toggle(k, e.control.value)),
                ft.Text(note, size=11, color=MUTED, expand=True),
                *([ft.IconButton(ft.Icons.SETTINGS, data=f"pub-setup-{key}",
                                 on_click=lambda e, k=key: setup_plugin(k))]
                  if plugin.kind == "api" else [])]))
        shown = [ft.Text(("✓ " if ok else "✗ ") + f"{name}: {message}", size=12,
                         color=GREEN if ok else "#FF6B7A")
                 for name, ok, message in pub["results"]]
        log = (page.client_storage.get("pub_log") or [])[-5:]
        return [
            ft.Row([ft.IconButton(ft.Icons.ARROW_BACK, on_click=back),
                    title("النشر", ft.Icons.SEND), ft.Container(expand=True),
                    ft.TextButton("الإضافات", icon=ft.Icons.EXTENSION, data="pub-plugins",
                                  on_click=lambda e: open_plugins())]),
            ft.TextField(multiline=True, min_lines=4, max_lines=10, value=pub["text"],
                         hint_text="اكتب المنشور هنا...", data="pub-text", on_change=set_text),
            ft.TextField(label="رابط صورة أو فيديو عام (لإنستجرام وتيك توك)", value=pub["media"],
                         data="pub-media", on_change=set_media, text_size=12),
            *([ft.TextField(label="موعد النشر — اختياري (YYYY-MM-DD HH:MM)", data="pub-when",
                            value=pub["when"], text_size=12,
                            on_change=lambda e: pub.__setitem__("when",
                                                                e.control.value or ""))]
              if api_on() else []),
            *([ft.Text("النشر رايح على الباك اند — كل منصة بتاخد نسختها.", size=11, color=CYAN)]
              if api_on() else []),
            ft.Row([ft.ElevatedButton("حسّنه بالمساعد", icon=ft.Icons.AUTO_AWESOME,
                                      data="pub-ai", bgcolor=PURPLE, color="#FFFFFF",
                                      on_click=improve),
                    ft.TextButton("تحديد الكل", data="pub-all", on_click=lambda e: select(True)),
                    ft.TextButton("إلغاء التحديد", data="pub-none",
                                  on_click=lambda e: select(False))], wrap=True),
            box(ft.Column([title("اختر المنصات", ft.Icons.CHECKLIST), *rows])),
            *([ft.ProgressBar(color=CYAN)] if pub["busy"] else []),
            ft.ElevatedButton("انشر", icon=ft.Icons.SEND, data="pub-go", bgcolor=BLUE,
                              color="#FFFFFF", on_click=confirm),
            *([box(ft.Column([title("النتيجة", ft.Icons.FACT_CHECK), *shown]))] if shown else []),
            *([box(ft.Column([title("آخر ما نُشر", ft.Icons.HISTORY),
                              *[ft.Text(f"{x['time']} · {'، '.join(x['to'])}: {x['text']}",
                                        size=11, color=MUTED) for x in reversed(log)]]))]
              if log else []),
        ]

    def open_assistant():
        state["view"] = "assistant"
        render()

    def assistant_view():
        chat = state["chat"]
        provider = page.client_storage.get("ai_provider") or (
            "claude" if page.client_storage.get("ai_key") else "gemini")
        key = page.client_storage.get(KEY_NAME[provider]) or (
            "local" if provider == "ollama" else None)

        def back(e):
            state["view"] = None
            render()

        def clear(e):
            chat.clear()
            render()

        head = ft.Row([ft.IconButton(ft.Icons.ARROW_BACK, on_click=back),
                       title("مساعدك الذكي", ft.Icons.SMART_TOY), ft.Container(expand=True),
                       ft.IconButton(ft.Icons.DELETE_SWEEP, data="chat-clear", on_click=clear)])
        if not key:
            return [head, box(ft.Column([
                ft.Text("يحتاج المساعد مفتاحاً مجانياً من Gemini (أو Claude) مرة واحدة.", size=13),
                ft.ElevatedButton("إعداد المفتاح", data="chat-setup", bgcolor=BLUE,
                                  color="#FFFFFF", on_click=lambda e: open_ai("ideas"))]))]

        def ask(text):
            text = (text or "").strip()
            if not text or state["chat_busy"]:
                return
            past = list(chat)
            chat.append(("user", text))
            state["chat_busy"] = True
            render()

            def work():
                try:
                    chat.append(("assistant", ai_request(key, assistant_system(), text,
                                                         provider, past[-10:], model_of(provider))))
                except ValueError as error:
                    chat.append(("assistant", "تعذر الرد: " + str(error)))
                finally:
                    state["chat_busy"] = False
                    render()

            page.run_thread(work)

        field = ft.TextField(hint_text="اكتب سؤالك...", expand=True, data="chat-input",
                             text_size=13, border_radius=12, filled=True, bgcolor="#0A0F35",
                             on_submit=lambda e: ask(e.control.value))
        send = ft.IconButton(ft.Icons.SEND, data="chat-send", bgcolor=PURPLE,
                             icon_color="#FFFFFF", tooltip="ابعت",
                             on_click=lambda e: ask(field.value))
        chips = [ft.OutlinedButton(q, data="chat-chip", on_click=lambda e, q=q: ask(q))
                 for q in ("ما أفضل منصة نمواً؟", "اقترح 3 منشورات لهذا الأسبوع", "لخّص أرقامي")]
        bubbles = [panel("chat_bubble")(t, mine=(r == "user")) for r, t in chat]
        if not chat:
            bubbles = [ft.Text("اسألني عن أرقامك، أو اطلب خطة أو منشورات جاهزة.", size=11,
                               color=MUTED),
                       ft.Row(chips, wrap=True, spacing=6)]
        return [panel("chat_page")(
            [head, *([ft.ProgressBar(color=PURPLE)] if state["chat_busy"] else [])],
            bubbles, panel("chat_composer")(field, send))]

    # ---------- مزوّدو الذكاء والوكيل الرئيسي ----------
    def ai_keys():
        if "ai_keys" not in state:
            state["ai_keys"] = store.load()
        return state["ai_keys"]

    def save_ai_keys():
        try:
            store.save(state["ai_keys"])
        except OSError as error:
            notify("تعذر حفظ المفاتيح: " + str(error))

    def ai_pins():
        return page.client_storage.get("ai_pin") or {}

    def router(task, pin=None):
        pinned = dict(ai_pins())
        if pin:
            pinned[task] = pin
        return Router(PROVIDERS, ai_keys(), pinned=pinned,
                      preferred=page.client_storage.get("ai_order") or [])

    def open_providers():
        state["view"] = "providers"
        render()

    def key_dialog(provider_key, index=None):
        provider = PROVIDERS[provider_key]
        entries = ai_keys().get(provider_key) or []
        current = entries[index] if index is not None and index < len(entries) else {}
        label = ft.TextField(label="اسم المفتاح (مثل: حسابي الأساسي)",
                             value=current.get("label", ""), data="key-label")
        value = ft.TextField(label="المفتاح", password=True, can_reveal_password=True,
                             value=current.get("key", ""), data="key-value")

        def save(e):
            name = (label.value or "").strip() or "مفتاح"
            secret = (value.value or "").strip()
            if index is None:
                if not secret:
                    notify("الصق المفتاح أولاً")
                    return
                store.add(state["ai_keys"], provider_key, name, secret)
            else:
                store.update(state["ai_keys"], provider_key, index, name, secret)
            save_ai_keys()
            page.close(dialog)
            render()

        def drop(e):
            store.remove(state["ai_keys"], provider_key, index)
            save_ai_keys()
            page.close(dialog)
            render()

        dialog = ft.AlertDialog(
            bgcolor=CARD, title=ft.Text(
                f"{provider.name}: " + ("تعديل مفتاح" if index is not None else "مفتاح جديد"),
                rtl=True),
            content=ft.Column([ft.Text(provider.help, size=12, rtl=True), label, value,
                               ft.Text("يُحفظ مشفّراً على جهازك، ولا يُكتب في الكود ولا في git.",
                                       size=11, color=MUTED, rtl=True)],
                              tight=True, width=380, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                     *([ft.TextButton("حذف", data="key-drop", on_click=drop)]
                       if index is not None else []),
                     ft.ElevatedButton("حفظ", data="key-save", bgcolor=BLUE,
                                       color="#FFFFFF", on_click=save)])
        page.open(dialog)

    def providers_view():
        keys = ai_keys()
        pins = ai_pins()

        def back(e):
            state["view"] = None
            render()

        def pin(task, provider_key):
            updated = dict(ai_pins())
            if provider_key:
                updated[task] = provider_key
            else:
                updated.pop(task, None)
            page.client_storage.set("ai_pin", updated)
            render()

        cards = []
        for provider_key, provider in PROVIDERS.items():
            entries = keys.get(provider_key) or []
            rows = [ft.Row([
                ft.Column([ft.Text(provider.name, weight=ft.FontWeight.BOLD),
                           ft.Text("، ".join(KIND_NAME[k] for k in provider.kinds()) or "—",
                                   size=11, color=CYAN)], spacing=0, expand=True),
                ft.Text(f"{len(entries)} مفتاح", size=11,
                        color=GREEN if entries else "#FFB020")])]
            for i, entry in enumerate(entries):
                rows.append(ft.Row([
                    ft.Text(entry.get("label") or "مفتاح", size=12, expand=True),
                    ft.Text(store.mask(entry.get("key")), size=11, color=MUTED),
                    ft.IconButton(ft.Icons.EDIT, data=f"key-edit-{provider_key}-{i}",
                                  on_click=lambda e, k=provider_key, i=i: key_dialog(k, i))]))
            rows.append(ft.ElevatedButton("إضافة مفتاح", icon=ft.Icons.ADD,
                                          data=f"key-add-{provider_key}", bgcolor=BLUE,
                                          color="#FFFFFF",
                                          on_click=lambda e, k=provider_key: key_dialog(k)))
            rows += [ft.Text(f"{model.label} · {KIND_NAME[model.kind]} · {price(model)}",
                             size=11, color=MUTED) for model in provider.models]
            cards.append(box(ft.Column(rows, spacing=6)))

        def pin_row(task, label):
            options = [ft.dropdown.Option(key="", text="الوكيل يختار (الأرخص ثم الأفضل)")]
            options += [ft.dropdown.Option(key=key, text=provider.name)
                        for key, provider in PROVIDERS.items() if provider.models_of(task)]
            return ft.Dropdown(label=label, value=pins.get(task) or None, data=f"pin-{task}",
                               options=options,
                               on_change=lambda e, t=task: pin(t, e.control.value))

        return [
            ft.Row([ft.IconButton(ft.Icons.ARROW_BACK, on_click=back),
                    title("مزوّدي الذكاء", ft.Icons.KEY), ft.Container(expand=True)]),
            ft.Text("أضف أي عدد من المفاتيح لكل مزوّد. الوكيل الرئيسي يختار المزوّد والموديل "
                    "لكل مهمة، ويبدّل تلقائياً لو فشل مفتاح أو نفد رصيده.", size=12,
                    color=MUTED),
            ft.Text(("المفاتيح مشفّرة بحساب ويندوز (DPAPI) داخل AppData." if store.encrypted()
                     else "المفاتيح في ملف بصلاحيات المستخدم فقط على هذا النظام."),
                    size=11, color=GREEN if store.encrypted() else "#FFB020"),
            box(ft.Column([title("تثبيت مزوّد لمهمة", ft.Icons.PUSH_PIN),
                           pin_row(IMAGE, "توليد الصور"), pin_row(TEXT, "النصوص والكتابة")])),
            *cards,
        ]

    def price(model):
        if model.cost == 0:
            return "مجاني"
        if model.cost is None:
            return "تكلفة غير معروفة"
        return "~$" + format(model.cost, ".3g") + " للطلب"

    def image_view(head, mode_bar):
        made = state["ai"]["image"]
        chosen = IMAGE_SIZES[made["size"] % len(IMAGE_SIZES)]

        def set_size(e):
            made["size"] = int(e.control.value or 0)
            render()

        def generate_image(e):
            prompt = (state["ai"]["text"] or "").strip()
            if not prompt:
                notify("اكتب وصف الصورة أولاً")
                return
            if made["busy"]:
                return
            made["busy"], made["error"] = True, ""
            made["tried"] = []
            render()
            size = IMAGE_SIZES[made["size"] % len(IMAGE_SIZES)]

            def work():
                try:
                    used, translated = prompt, ""
                    if arabic_prompt(prompt):
                        try:
                            done = router(TEXT).text(TRANSLATE_SYSTEM, [("user", prompt)])
                            if done.value.strip():
                                used = done.value.strip()
                                translated = used
                        except ProviderError:
                            translated = ("الموديل لا يفهم العربية: أضف مفتاح مزوّد نص "
                                          "لترجمة الوصف تلقائياً، أو اكتب الوصف بالإنجليزية.")
                    result = router(IMAGE).image(used, (size[1], size[2]))
                    media = result.value
                    folder = os.path.join(tempfile.gettempdir(), "wasla-images")
                    os.makedirs(folder, exist_ok=True)
                    path = os.path.join(
                        folder, f"ai-{datetime.now():%Y%m%d-%H%M%S}{media.extension}")
                    with open(path, "wb") as file:
                        file.write(media.data)
                    made.update(
                        data=base64.b64encode(media.data).decode(), url=media.url,
                        path=path, prompt=prompt,
                        width=media.width or size[1], height=media.height or size[2],
                        kb=max(1, len(media.data) // 1024), note=result.note,
                        capped=getattr(media, "capped", ""), translated=translated,
                        tried=[f"{name}: {message}" for name, _, message, _ in result.tried])
                except (ProviderError, ValueError, OSError) as error:
                    made["error"] = str(error) or "تعذر توليد الصورة"
                finally:
                    made["busy"] = False
                    render()

            page.run_thread(work)

        def save_image(e):
            posts.append({"id": max((p["id"] for p in posts), default=0) + 1,
                          "profile": active_user(),
                          "title": (made["prompt"] or "صورة")[:60], "text": made["prompt"],
                          "image": made["path"], "platform": "", "date": "", "status": "فكرة"})
            page.client_storage.set("posts", posts)
            notify("حُفظت الصورة في مركز المحتوى")

        items = [
            head, mode_bar,
            ft.Row([ft.Dropdown(label="المقاس", value=str(made["size"]), expand=1,
                                data="ai-image-size", on_change=set_size,
                                options=[ft.dropdown.Option(key=str(i), text=name)
                                         for i, (name, _, _) in enumerate(IMAGE_SIZES)]),
                    ft.Container(ft.TextButton("مزوّدي الذكاء", icon=ft.Icons.KEY,
                                               data="ai-image-key",
                                               on_click=lambda e: open_providers()),
                                 padding=ft.padding.only(top=8))]),
            ft.TextField(label="وصف الصورة", data="ai-image-prompt", multiline=True,
                         min_lines=2, max_lines=5, value=state["ai"]["text"],
                         on_change=lambda e: state["ai"].update(text=e.control.value or "")),
            ft.Row([ft.ElevatedButton("جاري التوليد..." if made["busy"] else "ولّد صورة",
                                      icon=ft.Icons.IMAGE, data="ai-image-go", bgcolor=BLUE,
                                      color="#FFFFFF", disabled=made["busy"],
                                      on_click=generate_image)]),
            ft.Text(f"المزوّد: {pinned_name(IMAGE)}", size=11, color=MUTED)]
        if made["error"]:
            items.append(ft.Text(made["error"], color="#FF6B7A"))
        if made["tried"]:
            items.append(ft.Text("جرّب قبله: " + "، ".join(made["tried"]), size=11,
                                 color="#FFB020"))
        if made["data"]:
            width = int(min(380, 400 * made["width"] / max(made["height"], 1)))
            items.append(box(ft.Column([
                ft.Image(src_base64=made["data"], width=width, fit=ft.ImageFit.CONTAIN,
                         border_radius=14),
                ft.Text(f"{made['width']}×{made['height']} · {made['kb']} كيلوبايت", size=11,
                        color=MUTED),
                ft.Text(made.get("note", ""), size=11, color=CYAN),
                *([ft.Text(made["capped"], size=11, color="#FFB020")] if made.get("capped") else []),
                *([ft.Text(made["translated"], size=11, color=MUTED)] if made.get("translated") else [])],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER)))
            items.append(ft.Row([
                ft.ElevatedButton("حفظ في المحتوى", icon=ft.Icons.SAVE, data="ai-image-save",
                                  on_click=save_image),
                ft.ElevatedButton("نسخ الرابط", icon=ft.Icons.LINK, data="ai-image-link",
                                  on_click=lambda e: (page.set_clipboard(made["url"]),
                                                      notify("تم نسخ الرابط"))),
                ft.ElevatedButton("فتح الصورة", icon=ft.Icons.OPEN_IN_NEW, data="ai-image-open",
                                  on_click=lambda e: page.launch_url(made["url"]))], wrap=True))
        return items

    def pinned_name(kind):
        fixed = ai_pins().get(kind)
        if fixed and fixed in PROVIDERS:
            return PROVIDERS[fixed].name
        ready = [p.name for k, p in PROVIDERS.items() if p.models_of(kind)
                 and (ai_keys().get(k) or [])]
        return "الوكيل يختار" + (f" ({len(ready)} جاهز)" if ready else " (لا يوجد مفتاح)")


    # ---------- الباك اند: جلسة، بلجنات، تقويم، سجل ----------
    def api_state():
        if state.get("api") is None:
            saved = api_client.load_session()
            state["api"] = {"email": saved.get("email", ""), "token": saved.get("token", ""),
                            "plugins": [], "posts": [], "days": [], "busy": False,
                            "error": "", "status": "", "mail": "", "password": "",
                            "when": "",
                            "filters": {"status": "", "platform": "", "from": "", "to": ""}}
        return state["api"]

    def api_base():
        return api_client.clean_base(page.client_storage.get("api_base") or "")

    def api_on():
        return bool(api_base() and api_state()["token"])

    def api_plugin(key):
        wanted = base(key)
        for item in api_state()["plugins"]:
            if (item.get("platform") or item.get("key") or "").lower() == wanted:
                return item
        return None

    def api_badge(key):
        """(النص، اللون، التفاصيل) من حالة السيرفر، أو None لو مفيش بيانات."""
        item = api_plugin(key)
        if not item:
            return None
        label = api_client.status_label(item)
        color = {"ready": GREEN, "needs_approval": "#FFC531", "paid": "#4C8DFF"}.get(
            (item.get("status") or ""), MUTED)
        bits = [item.get("status_note") or ""]
        if item.get("text_limit"):
            bits.append(f"{item['text_limit']} حرف")
        if item.get("hashtag_limit"):
            bits.append(f"{item['hashtag_limit']} هاشتاق")
        if item.get("max_media"):
            bits.append(f"{item['max_media']} مرفق")
        if item.get("media_required"):
            bits.append("وسائط مطلوبة")
        return label, color, " · ".join(x for x in bits if x)

    def month_range():
        first = date.today().replace(day=1)
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        return str(first), str(last)

    def api_sign(register=False):
        api = api_state()
        email = (api.get("mail") or "").strip()
        password = api.get("password") or ""
        if not api_base():
            notify("حدّد عنوان الباك اند أولاً")
            return
        if not email or not password:
            notify("اكتب الإيميل والباسورد")
            return
        if api["busy"]:
            return
        api["busy"], api["error"] = True, ""
        render()

        def work():
            try:
                token = api_client.login(api_base(), email, password, register=register)
                api_client.save_session(api_base(), token, email)
                api["token"], api["email"], api["password"] = token, email, ""
                notify("تم إنشاء الحساب والدخول" if register else "تم تسجيل الدخول")
            except (api_client.ApiError, ValueError, OSError) as error:
                api["error"] = str(error)
            finally:
                api["busy"] = False
                render()

        page.run_thread(work)

    def api_sign_out():
        api = api_state()
        api_client.clear_session()
        api.update(token="", email="", plugins=[], posts=[], days=[], error="", status="")
        notify("تم تسجيل الخروج")
        render()

    def api_load(kind="all"):
        api = api_state()
        if not api_on() or api["busy"]:
            return
        api["busy"], api["error"] = True, ""
        render()

        def work():
            try:
                if kind in ("all", "plugins"):
                    api["plugins"] = api_client.plugins(api_base(), api["token"])
                if kind in ("all", "posts"):
                    f = api["filters"]
                    api["posts"] = api_client.posts(api_base(), f.get("status", ""),
                                                    f.get("platform", ""), f.get("from", ""),
                                                    f.get("to", ""), api["token"])
                if kind in ("all", "calendar"):
                    start, end = month_range()
                    api["days"] = api_client.calendar(api_base(), start, end, api["token"])
            except (api_client.ApiError, ValueError) as error:
                api["error"] = str(error)
            finally:
                api["busy"] = False
                render()

        page.run_thread(work)

    def api_cancel(post_id):
        api = api_state()
        if not api_on() or api["busy"]:
            return
        api["busy"], api["error"] = True, ""
        render()

        def work():
            try:
                api_client.cancel_post(api_base(), post_id, api["token"])
                api["status"] = f"أُلغيت جدولة {post_id}"
                start, end = month_range()
                f = api["filters"]
                api["days"] = api_client.calendar(api_base(), start, end, api["token"])
                api["posts"] = api_client.posts(api_base(), f.get("status", ""),
                                                f.get("platform", ""), f.get("from", ""),
                                                f.get("to", ""), api["token"])
            except (api_client.ApiError, ValueError) as error:
                api["error"] = str(error)
            finally:
                api["busy"] = False
                render()

        page.run_thread(work)

    def open_calendar():
        state["view"] = "calendar"
        render()
        api_load("calendar")

    def api_gate(note="سجّل دخول الأول عشان تشوف بيانات السيرفر."):
        """شاشة صغيرة تظهر مكان أي شاشة بتحتاج حساب."""
        api = api_state()
        items = [box(ft.Column([ft.Text(note, size=12, color=MUTED),
                                *([ft.Text(api["error"], size=11, color="#FF6B7A")]
                                  if api["error"] else [])]))]
        if not api_base():
            items.append(ft.Text("مفيش عنوان باك اند في الإعدادات.", size=11, color=MUTED))
        items.append(ft.ElevatedButton("فتح الإعدادات", icon=ft.Icons.SETTINGS, data="api-settings",
                                       on_click=lambda e: go(TAB["settings"])))
        return items

    def calendar_view():
        api = api_state()
        start, end = month_range()
        head = ft.Row([ft.IconButton(ft.Icons.ARROW_BACK,
                                     on_click=lambda e: (state.update(view=None), render())),
                       title("تقويم المحتوى", ft.Icons.CALENDAR_MONTH), ft.Container(expand=True),
                       ft.TextButton("تحديث", data="cal-refresh",
                                     on_click=lambda e: api_load("calendar"))])
        if not api_on():
            return [head, *api_gate()]
        days = api["days"]
        blocks = []
        for day in days:
            items = day.get("posts") or []
            if not items:
                continue
            rows = []
            for post in items:
                scheduled = (post.get("status") or "") in ("scheduled", "مجدول")
                rows.append(ft.Row([
                    ft.Column([ft.Text(post.get("title") or post.get("preview") or "منشور",
                                       size=13, weight=ft.FontWeight.BOLD),
                               ft.Text(" · ".join(x for x in (
                                   post.get("status", ""),
                                   "، ".join(post.get("platforms") or []),
                                   post.get("at", "")) if x), size=11, color=MUTED)],
                              spacing=0, expand=True),
                    *([ft.TextButton("إلغاء الجدولة", data=f"cal-cancel-{post.get('id')}",
                                     on_click=lambda e, i=post.get("id"): api_cancel(i))]
                      if scheduled else [])]))
            blocks.append(box(ft.Column([ft.Text(day.get("date", ""), weight=ft.FontWeight.BOLD),
                                         *rows])))
        return [head,
                ft.Text(f"من {start} إلى {end}", size=11, color=MUTED),
                *([ft.ProgressBar(color=CYAN)] if api["busy"] else []),
                *([ft.Text(api["error"], size=12, color="#FF6B7A")] if api["error"] else []),
                *([ft.Text(api["status"], size=12, color=CYAN)] if api["status"] else []),
                *(blocks or [box(ft.Text("مفيش منشورات في الشهر ده.", size=12, color=MUTED))])]

    def api_posts_block():
        """سجل السيرفر مع الفلاتر وزر إلغاء الجدولة."""
        api = api_state()
        if not api_on():
            return [box(ft.Column([title("سجل السيرفر", ft.Icons.CLOUD_OFF), *api_gate()]))]
        f = api["filters"]

        def set_filter(name, value):
            f[name] = "" if value in (None, "all") else value
            api_load("posts")

        rows = [box(ft.Column([
            title("سجل السيرفر", ft.Icons.CLOUD),
            ft.Row([
                ft.Dropdown(data="api-status", width=150, text_size=12,
                            label="الحالة", value=f["status"] or None,
                            options=[ft.dropdown.Option("all", "الكل"),
                                     ft.dropdown.Option("scheduled", "مجدول"),
                                     ft.dropdown.Option("draft", "مسودة"),
                                     ft.dropdown.Option("published", "منشور"),
                                     ft.dropdown.Option("failed", "فاشل")],
                            on_change=lambda e: set_filter("status", e.control.value)),
                ft.Dropdown(data="api-platform", width=150, text_size=12,
                            label="المنصة", value=f["platform"] or None,
                            options=[ft.dropdown.Option("all", "الكل"),
                                     *[ft.dropdown.Option(k, ALL[k][1]) for k in ALL]],
                            on_change=lambda e: set_filter("platform", e.control.value)),
                ft.TextField(label="من", data="api-from", width=130, text_size=12,
                             value=f["from"], hint_text="2026-12-01",
                             on_change=lambda e: f.__setitem__("from", e.control.value or "")),
                ft.TextField(label="إلى", data="api-to", width=130, text_size=12,
                             value=f["to"], hint_text="2026-12-31",
                             on_change=lambda e: f.__setitem__("to", e.control.value or "")),
            ], wrap=True),
            ft.Row([ft.ElevatedButton("تحديث", data="api-load-posts", bgcolor=BLUE,
                                      color="#FFFFFF", on_click=lambda e: api_load("posts")),
                    ft.TextButton("التقويم", data="api-calendar", on_click=lambda e: open_calendar())]),
            *([ft.ProgressBar(color=CYAN)] if api["busy"] else []),
            *([ft.Text(api["error"], size=12, color="#FF6B7A")] if api["error"] else []),
            *[ft.Row([
                ft.Column([ft.Text(p.get("title") or p.get("preview") or "منشور", size=13),
                           ft.Text(" · ".join(x for x in (p.get("status", ""),
                                                          p.get("at", "")) if x),
                                   size=11, color=MUTED)], spacing=0, expand=True),
                *([ft.TextButton("إلغاء الجدولة", data=f"api-cancel-{p.get('id')}",
                                 on_click=lambda e, i=p.get("id"): api_cancel(i))]
                  if (p.get("status") or "") in ("scheduled", "مجدول") else [])])
              for p in api["posts"][:20]],
        ]))]
        return rows

    # ---------- المساعدون المتخصصون ----------
    def agents_state():
        if state.get("agents") is None:
            saved = page.client_storage.get("agents") or []
            items = agents_mod.merge(saved)
            state["agents"] = {"items": items, "active": items[0]["key"],
                               "main": page.client_storage.get("agent_main") or [],
                               "chats": page.client_storage.get(
                                   f"agent_chats_{active_user()}") or [],
                               "tasks": page.client_storage.get(
                                   f"agent_tasks_{active_user()}") or [],
                               "active_chat": "",
                               "busy": False, "error": "", "note": "", "actions": [],
                               "missing": [], "server": False,
                               "command": "", "input": ""}
        return state["agents"]

    def agents_save():
        data = agents_state()
        page.client_storage.set("agents", data["items"])
        page.client_storage.set("agent_main", data["main"][-40:])
        page.client_storage.set(f"agent_chats_{active_user()}", data.get("chats") or [])
        page.client_storage.set(f"agent_tasks_{active_user()}", data.get("tasks") or [])

    def agents_context():
        api = api_state()
        online = api_on()
        return agents_mod.context(online,
                                  posts_count=len(api.get("posts") or []),
                                  inbox_count=len(api.get("inbox") or []),
                                  stats=api.get("stats") or {},
                                  local_posts=len(mine(posts)))

    def open_agents():
        state["view"] = "agents"
        render()
        agents_load()

    def agents_load():
        """قائمة المساعدين وبرومبتاتهم من السيرفر لما يكون متصل."""
        data = agents_state()
        if not api_on() or data["busy"]:
            return
        data["busy"] = True
        render()

        def work():
            try:
                server = api_client.assistants(api_base(), api_state()["token"])
                by_key = {str(item.get("id") or item.get("key")): item
                          for item in (server or []) if isinstance(item, dict)}
                for item in data["items"]:
                    found = by_key.get(item["key"])
                    if found and found.get("system"):
                        item["system"] = found["system"]
                        item["customized"] = bool(found.get("is_customized"))
                data["server"] = True
            except (api_client.ApiError, ValueError) as error:
                data["error"] = str(error)
            finally:
                data["busy"] = False
                render()

        page.run_thread(work)

    def agent_save_prompt(item):
        agents_save()
        if not api_on():
            return
        try:
            api_client.set_assistant_prompt(api_base(), item["key"], item["system"],
                                            api_state()["token"])
        except (api_client.ApiError, ValueError) as error:
            agents_state()["error"] = "اتحفظ على الجهاز بس: " + str(error)

    def agent_run(key, prompt, to_main=False):
        data = agents_state()
        if data["busy"]:
            return
        item = agents_mod.find(data["items"], key)
        if not (prompt or "").strip():
            notify("اكتب المطلوب الأول")
            return
        data["busy"], data["error"] = True, ""
        render()

        def work():
            try:
                if api_on():
                    reply = api_client.assistant_run(
                        api_base(), item["key"], prompt,
                        context={"days": 30},
                        provider=item.get("provider", ""),
                        model=item.get("model", ""),
                        history=item["chat"][-20:],
                        token=api_state()["token"])
                    answer = (reply or {}).get("reply") or ""
                    note = " · ".join(x for x in (reply.get("provider") or "",
                                                  reply.get("model") or "") if x) or "السيرفر"
                    data["actions"] = agents_mod.normalize_actions(reply.get("actions"))
                    data["missing"] = [str(x) for x in (reply.get("missing") or [])]
                    if reply.get("needs_key"):
                        data["error"] = "السيرفر محتاج مفتاح مزوّد — أضف مفتاح من «مزوّدي الذكاء»"
                else:
                    system = item["system"] + "\n\nسياق البيانات:\n" + agents_context()
                    history = [(m.get("role", "user"), m["text"]) for m in item["chat"][-8:]]
                    result = router(TEXT, pin=item["provider"] or None).text(
                        system, history + [("user", prompt)])
                    answer = result.value or ""
                    note = result.note
                    action = agents_mod.parse_action(answer)
                    data["actions"] = ([{"kind": action[0], "target": action[1],
                                         "text": action[2], "when": action[1]}]
                                       if action else [])
                    data["missing"] = []
                clean = agents_mod.strip_action(answer)
                item["chat"].append({"role": "user", "text": prompt})
                item["chat"].append({"role": "assistant", "text": clean, "note": note})
                if to_main:
                    data["main"].append({"role": "assistant", "text": clean,
                                         "by": item["name"]})
                    panel("agents_chat")()["messages"].append(
                        {"role": "assistant", "text": clean, "by": item["name"],
                         "note": note, "when": f"{datetime.now():%H:%M}",
                         "action": (data.get("actions") or [None])[0]})
                    task = next((t for t in data["tasks"]
                                 if t["text"] == prompt and t["status"] == "شغال"), None)
                    if task:
                        task["status"] = "محتاج موافقة" if data.get("actions") else "خلص"
                data["note"] = f"{item['name']} · {note}"
                agents_save()
            except (ProviderError, ValueError, api_client.ApiError) as error:
                data["error"] = str(error)
            finally:
                data["busy"] = False
                render()

        page.run_thread(work)

    def agent_dispatch(command):
        data = agents_state()
        command = (command or "").strip()
        if not command:
            notify("اكتب أمرك للمساعد الرئيسي")
            return
        key = agents_mod.choose(command)
        item = agents_mod.find(data["items"], key)
        if key == "linker" and panel("chat_link")(command, data):
            data["active"], data["note"] = key, "فتحت صفحة الربط — سجّل دخولك انت"
            agents_save()
            render()
            return
        data["main"].append({"role": "user", "text": command})
        chat = panel("agents_chat")()
        chat["messages"].append({"role": "user", "text": command,
                                 "when": f"{datetime.now():%Y-%m-%d %H:%M}", "by": "محمد"})
        data["tasks"].append({"id": f"t{len(data['tasks']) + 1}",
                              "text": command, "status": "شغال", "owner": item["name"],
                              "when": f"{datetime.now():%Y-%m-%d %H:%M}", "chat": chat["id"]})
        data["active"] = key
        data["note"] = f"وزّعت الأمر على: {item['name']}"
        agent_run(key, command, to_main=True)

    def agent_confirm(action=None):
        """تأكيد صريح قبل أي إجراء حقيقي على المنصات."""
        data = agents_state()
        action = action or (data.get("actions") or [None])[0]
        if not action:
            return
        kind, target, body = action["kind"], action["target"], action["text"]
        if not api_on():
            notify("الإجراء ده محتاج اتصال بالباك اند — سجّل الدخول الأول")
            return
        label = ("رد على تعليق" if kind == "reply" else "جدولة منشور")
        when = action.get("when") or ""

        def go(e):
            page.close(dialog)
            data["busy"], data["error"] = True, ""
            render()

            def work():
                try:
                    if kind == "reply":
                        api_client.inbox_reply(api_base(), target, body,
                                               api_state()["token"])
                    else:
                        api_client.create_post(api_base(), body, [],
                                               scheduled_for=when or target,
                                               token=api_state()["token"])
                    data["note"] = f"تم: {label}"
                    data["actions"] = []
                except (api_client.ApiError, ValueError) as error:
                    data["error"] = str(error)
                finally:
                    data["busy"] = False
                    render()

            page.run_thread(work)

        dialog = ft.AlertDialog(
            bgcolor=CARD, title=ft.Text(f"تأكيد: {label}", rtl=True),
            content=ft.Column([
                ft.Text(f"الهدف: {target}", rtl=True, size=12, color=MUTED),
                ft.Text(body, rtl=True, selectable=True)], tight=True, width=380),
            actions=[ft.TextButton("إلغاء", on_click=lambda e: page.close(dialog)),
                     ft.ElevatedButton("تأكيد التنفيذ", data="agent-confirm-go",
                                       bgcolor=GREEN, color="#04251A", on_click=go)])
        page.open(dialog)

    def agent_bubble(message):
        mine = message.get("role") == "user"
        who = "أنت" if mine else (message.get("by") or "المساعد")
        text = message.get("text", "")
        return ft.Container(
            ft.Column([ft.Text(who, size=10, color=MUTED),
                       ft.Text(text, size=12, selectable=True,
                               text_align=ft.TextAlign.RIGHT),
                       *link_buttons(text, "agent-link"),
                       *([panel("link_button")(message["link"])]
                         if message.get("link") else [])], spacing=2),
            bgcolor=BLUE if mine else CARD, border_radius=10, padding=10)

    def panel(name):
        """شاشات المساعدين الجديدة من panels.py باحتياجاتها من هنا."""
        return panels.build({
            "state": state, "render": render, "notify": notify, "page": page,
            "posts": posts, "accounts": accounts, "ai_keys": ai_keys, "router": router,
            "store_accounts": store_accounts, "active_user": active_user,
            "open_providers": open_providers, "open_link": open_link,
            "account_link": account_link, "base": base, "ALL": ALL, "FIELDS": FIELDS,
            "NO_READ": NO_READ, "LOGIN_URLS": LOGIN_URLS,
            "browser_window": browser_window, "arabic_prompt": arabic_prompt,
            "TRANSLATE_SYSTEM": TRANSLATE_SYSTEM, "ProviderError": ProviderError,
            "TEXT": TEXT, "IMAGE": IMAGE, "VIDEO": VIDEO, "store": store,
            "IMAGE_SIZES": IMAGE_SIZES, "navigate": navigate, "agents_state": agents_state,
            "agents_save": agents_save, "agent_dispatch": agent_dispatch, "re": re, "MUTED": MUTED,
            "CARD": CARD, "GREEN": GREEN, "CYAN": CYAN, "BLUE": BLUE,
            "PURPLE": PURPLE, "LINE": LINE, "BG": BG, "CATEGORIES": CATEGORIES, "title": title, "box": box,
            "publishers": publishers, "pub_creds": pub_creds,
            "setup_plugin": setup_plugin, "open_plugins": open_plugins,
            "PROVIDERS": PROVIDERS, "PUBLISHERS": PUBLISHERS,
            "plugin_key": plugin_key, "AI_TOOLS": AI_TOOLS,
            "TOOL_URL": TOOL_URL, "KEY_NAME": KEY_NAME, "ai_request": ai_request,
            "open_ai": open_ai, "assistant_system": assistant_system,
            "model_of": model_of, "open_assistant": open_assistant})[name]

    def agents_view():
        data = agents_state()
        item = agents_mod.find(data["items"], data["active"])
        online = api_on()
        banner = ft.Row([
            ft.Text("●", size=11, color=GREEN if online else "#FFC531"),
            ft.Text(("متصل بالباك اند — المساعدين بيقروا بياناتك الحقيقية" if online
                     else "غير متصل — المساعدين بيشتغلوا على بيانات الجهاز ويقولوا إنها ناقصة"),
                    size=11, color=GREEN if online else "#FFC531", data="agents-context")],
            wrap=True)

        flt = data.get("filter", "all")
        shown = [entry for entry in data["items"]
                 if flt == "all"
                 or (flt == "custom" and entry.get("custom"))
                 or (flt == "linked" and not entry.get("custom") and online)]
        cards = []
        for entry in shown:
            active = entry["key"] == data["active"]
            label = ("رئيسي" if entry["key"] == "manager"
                     else "مخصص" if entry.get("custom")
                     else "مربوط بالسيرفر" if online else "محلي")
            color = CYAN if entry["key"] == "manager" else (
                PURPLE if entry.get("custom") else (GREEN if online else MUTED))
            cards.append(ft.Container(
                ft.Row([ft.Icon(panel("AGENT_ICONS").get(entry.get("icon"), ft.Icons.SMART_TOY),
                                size=18, color=color),
                        ft.Column([ft.Text(entry["name"], size=13,
                                           weight=ft.FontWeight.BOLD),
                                   ft.Text(entry["mission"], size=10, color=MUTED,
                                           max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)],
                                  spacing=0, expand=True),
                        panel("need_badge")(entry),
                        ft.Container(ft.Text(label, size=9, color=color),
                                     padding=ft.padding.symmetric(3, 8), border_radius=8,
                                     bgcolor="#0E2230", data=f"agent-badge-{entry['key']}")],
                       spacing=8),
                padding=ft.padding.symmetric(8, 10), border_radius=12, bgcolor=CARD,
                border=ft.border.all(1, CYAN if active else LINE),
                data=f"agent-card-{entry['key']}",
                on_click=lambda e, k=entry["key"]: (data.update(active=k), render())))

        prompt_box = ft.TextField(
            label="برومبت النظام (تقدر تعدّله)", data="agent-system", multiline=True,
            min_lines=3, max_lines=8, text_size=12, value=item["system"],
            on_change=lambda e, it=item: (it.__setitem__("system", e.control.value or ""),
                                          agent_save_prompt(it)))

        provider = ft.Dropdown(
            label="المزوّد", data="agent-provider", width=200, text_size=12,
            value=item["provider"] or None,
            options=[ft.dropdown.Option("", "تلقائي (الأرخص)"),
                     *[ft.dropdown.Option(k, PROVIDERS[k].name) for k in TEXT_PROVIDERS]],
            on_change=lambda e, it=item: (it.__setitem__("provider",
                                                         e.control.value or ""),
                                          agents_save(), render()))

        chat = [agent_bubble(message) for message in item["chat"][-8:]]
        action_row = []
        for index, action in enumerate(data.get("actions") or []):
            action_row.append(box(ft.Column([
                ft.Text(("مقترح: رد على تعليق" if action["kind"] == "reply"
                         else "مقترح: جدولة منشور"), size=11, color="#FFC531"),
                ft.Text(action["text"], size=12, selectable=True),
                *link_buttons(action["text"], "action-link"),
                ft.Row([ft.Text(f"الهدف: {action['target'] or '—'}", size=10, color=MUTED),
                        *([ft.Text(f"الموعد: {action['when']}", size=10, color=MUTED)]
                          if action.get("when") else []),
                        ft.ElevatedButton("تنفيذ بعد تأكيد", data=f"agent-action-{index}",
                                          bgcolor="#14503F", color="#FFFFFF",
                                          on_click=lambda e, a=action: agent_confirm(a))],
                       wrap=True)])))
        if data.get("missing"):
            action_row.append(ft.Text("ناقص بيانات: " + " · ".join(data["missing"]),
                                      size=11, color="#FFC531"))

        main_chat = [agent_bubble(message) for message in data["main"][-6:]]
        return [
            ft.Row([ft.IconButton(ft.Icons.ARROW_BACK,
                                  on_click=lambda e: (state.update(view=None), render())),
                    title("المساعدون", ft.Icons.GROUPS), ft.Container(expand=True),
                    *([ft.ProgressBar(color=PURPLE, width=90)] if data["busy"] else [])]),
            banner,
            ft.Row([
                ft.ElevatedButton("مساعد جديد", icon=ft.Icons.ADD, data="agent-new",
                                  bgcolor=BLUE, color="#FFFFFF",
                                  on_click=lambda e: panel("new_agent_dialog")()),
                ft.ElevatedButton("أدوات الذكاء", icon=ft.Icons.SMART_TOY, data="agent-ai-tools",
                                  bgcolor=CARD, on_click=lambda e: (state.update(view="ai"),
                                                                    render())),
                ft.ElevatedButton("محادثة جديدة", icon=ft.Icons.ADD_COMMENT,
                                  data="agent-new-chat", bgcolor=CARD,
                                  on_click=lambda e: (data.update(main=[], actions=[],
                                                                  note="محادثة جديدة"),
                                                      render())),
                *[ft.ElevatedButton(name, data=f"agent-filter-{key}",
                                    bgcolor=BLUE if flt == key else CARD, color="#FFFFFF",
                                    on_click=lambda e, k=key: (data.update(filter=k), render()))
                  for key, name in (("all", "الكل"), ("linked", "المربوط"),
                                    ("custom", "المخصص"))],
            ], wrap=True),
            panel("group_chat")(),
            panel("tasks_panel")(),
            ft.Row(cards, wrap=True),
            *([*panel("media_assistant")(item["key"])] if item["key"] in ("image", "video") else
              [*panel("linker_assistant")()] if item["key"] == "linker" else
              [box(ft.Column([
                title(item["name"], ft.Icons.PERSON),
                ft.Text(item["mission"], size=11, color=MUTED),
                prompt_box, provider,
                *chat,
                ft.TextField(hint_text="اكتب المطلوب لهذا المساعد...", data="agent-input",
                             text_size=12, value=data["input"],
                             on_change=lambda e: data.__setitem__("input",
                                                                  e.control.value or ""),
                             on_submit=lambda e: (agent_run(data["active"], e.control.value),
                                                  data.__setitem__("input", ""))),
                ft.ElevatedButton("شغّل", data="agent-run", bgcolor=BLUE, color="#FFFFFF",
                                  on_click=lambda e: agent_run(data["active"], data["input"])),
                *action_row]))]),
            *([ft.Text(data["note"], size=11, color=CYAN)] if data["note"] else []),
            *([ft.Text(data["error"], size=12, color="#FF6B7A")] if data["error"] else []),
        ]

    # ---------- صندوق الوارد ----------
    def inbox_filter():
        api = api_state()
        if "inbox_filter" not in api:
            api["inbox_filter"] = {"unread": False, "kind": "", "account_id": ""}
            api["inbox"] = []
            api["reply_text"] = ""
            api["reply_for"] = ""
        return api["inbox_filter"]

    def open_inbox():
        state["view"] = "inbox"
        render()
        inbox_load()

    def inbox_load():
        api = api_state()
        if not api_on() or api["busy"]:
            return
        f = inbox_filter()
        api["busy"], api["error"] = True, ""
        render()

        def work():
            try:
                api["inbox"] = api_client.inbox(api_base(), f["unread"], f["kind"],
                                                f["account_id"], api["token"])
            except (api_client.ApiError, ValueError) as error:
                api["error"] = str(error)
            finally:
                api["busy"] = False
                render()

        page.run_thread(work)

    def inbox_act(work_fn, message=""):
        api = api_state()
        if not api_on() or api["busy"]:
            return
        api["busy"], api["error"], api["status"] = True, "", ""
        render()

        def work():
            try:
                result = work_fn()
                api["status"] = message or "تم"
                if isinstance(result, dict) and result.get("text"):
                    api["reply_text"] = result["text"]
                    api["reply_for"] = str(result.get("id", ""))
                api["inbox"] = api_client.inbox(api_base(), inbox_filter()["unread"],
                                                inbox_filter()["kind"],
                                                inbox_filter()["account_id"], api["token"])
            except (api_client.ApiError, ValueError) as error:
                api["error"] = str(error)
            finally:
                api["busy"] = False
                render()

        page.run_thread(work)

    def inbox_sync_now():
        api = api_state()
        inbox_act(lambda: api_client.inbox_sync(api_base(), api["token"]),
                  "تم سحب التعليقات الجديدة")

    def inbox_view():
        api = api_state()
        f = inbox_filter()
        head = ft.Row([ft.IconButton(ft.Icons.ARROW_BACK,
                                     on_click=lambda e: (state.update(view=None), render())),
                       title("صندوق الوارد", ft.Icons.FORUM), ft.Container(expand=True),
                       ft.TextButton("سحب الجديد", data="inbox-sync", on_click=lambda e: inbox_sync_now())])
        if not api_on():
            return [head, *api_gate("سجّل دخول عشان تشوف صندوق الوارد.")]

        def set_filter(name, value):
            f[name] = value
            inbox_load()

        controls = box(ft.Column([
            ft.Row([
                ft.Checkbox(label="غير المقروء فقط", data="inbox-unread", value=f["unread"],
                            on_change=lambda e: set_filter("unread", bool(e.control.value))),
                ft.Dropdown(data="inbox-kind", width=170, text_size=12, label="النوع",
                            value=f["kind"] or None,
                            options=[ft.dropdown.Option("all", "الكل"),
                                     ft.dropdown.Option("comment", "تعليق"),
                                     ft.dropdown.Option("mention", "إشارة"),
                                     ft.dropdown.Option("message", "رسالة")],
                            on_change=lambda e: set_filter(
                                "kind", "" if e.control.value in (None, "all") else e.control.value)),
                ft.TextField(label="الحساب", data="inbox-account", width=170, text_size=12,
                             value=f["account_id"],
                             on_change=lambda e: f.__setitem__("account_id",
                                                               e.control.value or "")),
                ft.ElevatedButton("تحديث", data="inbox-load", bgcolor=BLUE, color="#FFFFFF",
                                  on_click=lambda e: inbox_load()),
            ], wrap=True)]))

        items = []
        for item in api["inbox"][:30]:
            ident = str(item.get("id", ""))
            unsupported = "capability_not_supported" in str(item.get("error", ""))
            items.append(box(ft.Column([
                ft.Text(f"{item.get('author') or 'مستخدم'} · {item.get('platform', '')}",
                        size=12, weight=ft.FontWeight.BOLD),
                ft.Text(item.get("text") or item.get("body") or "", size=12, selectable=True),
                ft.Text(" · ".join(x for x in (item.get("kind", ""),
                                               "غير مقروء" if item.get("unread") else "مقروء",
                                               item.get("account_id", "")) if x),
                        size=10, color=MUTED),
                *([ft.Text("المنصة دي مش بتدعم الخاصية دي", size=11, color="#FFC531")]
                  if unsupported else []),
                ft.Row([
                    ft.TextButton("اقترح رد", data=f"inbox-suggest-{ident}",
                                  on_click=lambda e, i=ident: inbox_act(
                                      lambda: api_client.inbox_suggest(api_base(), i, api["token"]),
                                      "جهّزت اقتراح رد (مش مبعوت)")),
                    *([ft.TextField(label="الرد", data=f"inbox-text-{ident}", text_size=12,
                                    value=api["reply_text"] if api["reply_for"] == ident else "",
                                    on_change=lambda e: api.__setitem__(
                                        "reply_text", e.control.value or ""), width=260,
                                    multiline=True, min_lines=1, max_lines=4)]),
                    ft.ElevatedButton("إرسال", data=f"inbox-send-{ident}", bgcolor=GREEN,
                                      color="#04251A",
                                      on_click=lambda e, i=ident: inbox_act(
                                          lambda: api_client.inbox_reply(
                                              api_base(), i, api["reply_text"], api["token"]),
                                          "اتبعت الرد")),
                    ft.TextButton("تم القراءة", data=f"inbox-read-{ident}",
                                  on_click=lambda e, i=ident: inbox_act(
                                      lambda: api_client.inbox_read(api_base(), i, api["token"]),
                                      "اتعلّم كمقروء")),
                    ft.TextButton("صنّف تاني", data=f"inbox-classify-{ident}",
                                  on_click=lambda e, i=ident: inbox_act(
                                      lambda: api_client.inbox_classify(api_base(), i,
                                                                        api["token"]),
                                      "اتصنّف من جديد")),
                ], wrap=True),
            ])))
        if not items:
            items.append(box(ft.Text("مفيش تعليقات هنا.", size=12, color=MUTED)))
        return [head, controls,
                *([ft.ProgressBar(color=CYAN)] if api["busy"] else []),
                *([ft.Text(api["error"], size=12, color="#FF6B7A")] if api["error"] else []),
                *([ft.Text(api["status"], size=12, color=CYAN)] if api["status"] else []),
                *items]

    # ---------- الإحصائيات ----------
    def open_stats():
        state["view"] = "stats"
        render()
        stats_load()

    def stats_load():
        api = api_state()
        if not api_on() or api["busy"]:
            return
        api["busy"], api["error"] = True, ""
        render()

        def work():
            try:
                api["stats_health"] = api_client.stats_health(api_base(), api["token"])
                api["stats"] = {
                    "summary": api_client.stats_summary(api_base(), 30, api["token"]),
                    "platforms": api_client.stats_platforms(api_base(), api["token"]),
                    "posts": api_client.stats_posts(api_base(), api["token"]),
                    "times": api_client.stats_best_times(api_base(), api["token"]),
                    "report": api_client.stats_report(api_base(), "weekly", api["token"]),
                }
            except (api_client.ApiError, ValueError) as error:
                api["error"] = str(error)
            finally:
                api["busy"] = False
                render()

        page.run_thread(work)

    def stats_view():
        api = api_state()
        head = ft.Row([ft.IconButton(ft.Icons.ARROW_BACK,
                                     on_click=lambda e: (state.update(view=None), render())),
                       title("الإحصائيات", ft.Icons.INSIGHTS), ft.Container(expand=True),
                       ft.TextButton("تحديث", data="stats-load", on_click=lambda e: stats_load()),
                       ft.TextButton("سحب الأرقام", data="stats-sync",
                                     on_click=lambda e: stats_sync_now())])
        if not api_on():
            return [head, *api_gate("سجّل دخول عشان تشوف الإحصائيات.")]
        health = api.get("stats_health") or {}
        if health.get("has_data") is False:
            return [head, box(ft.Column([ft.Text("لسه مفيش بيانات", size=15,
                                                 weight=ft.FontWeight.BOLD),
                                         ft.Text("اضغط «سحب الأرقام» عشان الباك اند يجيب أرقام "
                                                 "حساباتك الأول.", size=12, color=MUTED)])),
                    *([ft.ProgressBar(color=CYAN)] if api["busy"] else []),
                    *([ft.Text(api["error"], size=12, color="#FF6B7A")] if api["error"] else [])]
        data = api.get("stats") or {}
        summary = data.get("summary") or {}
        platforms = data.get("platforms") or []
        best = data.get("times") or []
        report = data.get("report") or {}

        def metric(label, value):
            return ft.Container(ft.Column([ft.Text(str(value), size=18,
                                                   weight=ft.FontWeight.BOLD),
                                           ft.Text(label, size=11, color=MUTED)],
                                          spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                width=140, padding=10)

        cards = ft.Row([
            metric("متابعون", summary.get("followers", "—")),
            metric("مشاهدات", summary.get("views", "—")),
            metric("تفاعل", summary.get("engagement", "—")),
            metric("منشورات", summary.get("posts", "—"))], spacing=8)
        rows = [box(ft.Column([title("الملخص — 30 يوم", ft.Icons.INSIGHTS), cards]))]
        if platforms:
            rows.append(box(ft.Column([
                title("مقارنة المنصات", ft.Icons.BAR_CHART),
                *[ft.Text(f"{p.get('platform', '')}: {p.get('followers', '—')} متابع · "
                          f"{p.get('engagement', '—')} تفاعل", size=12)
                  for p in platforms[:10]]])))
        posts = data.get("posts") or []
        if posts:
            rows.append(box(ft.Column([
                title("أداء المنشورات", ft.Icons.TRENDING_UP),
                *[ft.Text(f"{p.get('title') or p.get('preview') or 'منشور'} — "
                          f"{p.get('likes', 0)} إعجاب · {p.get('comments', 0)} تعليق", size=12)
                  for p in mine(posts)[:10]]])))
        if best:
            rows.append(box(ft.Column([
                title("أفضل أوقات النشر", ft.Icons.SCHEDULE),
                *[ft.Text(f"{b.get('day', '')} {b.get('hour', '')}: {b.get('score', '')}", size=12)
                  for b in best[:8]]])))
        if report:
            text = report.get("text") or report.get("summary") or ""
            if text:
                rows.append(box(ft.Column([title("التقرير الأسبوعي", ft.Icons.DESCRIPTION),
                                           ft.Text(str(text), size=12, selectable=True)])))
        return [head, *([ft.ProgressBar(color=CYAN)] if api["busy"] else []),
                *([ft.Text(api["error"], size=12, color="#FF6B7A")] if api["error"] else []),
                *rows]

    def stats_sync_now():
        api = api_state()
        if not api_on() or api["busy"]:
            return
        api["busy"], api["error"] = True, ""
        render()

        def work():
            try:
                api_client.stats_sync(api_base(), api["token"])
                api["status"] = "الباك اند بيسحب الأرقام دلوقتي"
            except (api_client.ApiError, ValueError) as error:
                api["error"] = str(error)
            finally:
                api["busy"] = False
                render()

        page.run_thread(work)

    # ---------- مكتبة الميديا ----------
    def open_media():
        state["view"] = "media"
        render()
        media_load()

    def media_load():
        api = api_state()
        if not api_on() or api["busy"]:
            return
        api["busy"], api["error"] = True, ""
        render()

        def work():
            try:
                api["media"] = api_client.media_list(api_base(), api["token"])
            except (api_client.ApiError, ValueError) as error:
                api["error"] = str(error)
            finally:
                api["busy"] = False
                render()

        page.run_thread(work)

    def media_pick(e):
        api = api_state()
        path = (e.files and e.files[0].path) or ""
        if not path:
            return
        api["busy"], api["error"] = True, ""
        render()

        def work():
            try:
                item = api_client.media_upload(api_base(), path, api["token"])
                api["status"] = f"ارتفع: {item.get('url', '')}"
                api["media"] = api_client.media_list(api_base(), api["token"])
            except (api_client.ApiError, ValueError) as error:
                api["error"] = str(error)
            finally:
                api["busy"] = False
                render()

        page.run_thread(work)

    def media_delete(item_id):
        api = api_state()
        api["busy"], api["error"] = True, ""
        render()

        def work():
            try:
                api_client.media_delete(api_base(), item_id, api["token"])
                api["media"] = api_client.media_list(api_base(), api["token"])
                api["status"] = "اتمسح"
            except (api_client.ApiError, ValueError) as error:
                api["error"] = str(error)
            finally:
                api["busy"] = False
                render()

        page.run_thread(work)

    def media_view():
        api = api_state()
        api.setdefault("media", [])
        picker = ft.FilePicker(on_result=media_pick)
        page.overlay.append(picker)
        head = ft.Row([ft.IconButton(ft.Icons.ARROW_BACK,
                                     on_click=lambda e: (state.update(view=None), render())),
                       title("مكتبة الميديا", ft.Icons.PERM_MEDIA), ft.Container(expand=True),
                       ft.TextButton("تحديث", data="media-load", on_click=lambda e: media_load())])
        if not api_on():
            return [head, *api_gate("سجّل دخول عشان تشوف مكتبة الميديا.")]
        rows = []
        for item in api["media"][:40]:
            rows.append(box(ft.Row([
                ft.Column([ft.Text(item.get("filename") or item.get("id", ""), size=12),
                           ft.Text(f"{item.get('kind', '')} · {item.get('size', '')} بايت",
                                   size=10, color=MUTED)], spacing=0, expand=True),
                ft.TextButton("افتح", data=f"media-open-{item.get('id')}",
                              on_click=lambda e, u=item.get("url"): page.launch_url(u or api_base())),
                ft.IconButton(ft.Icons.DELETE_OUTLINE, data=f"media-del-{item.get('id')}",
                              on_click=lambda e, i=item.get("id"): media_delete(i))])))
        return [head,
                ft.Row([ft.ElevatedButton("ارفع ملف", icon=ft.Icons.UPLOAD_FILE, data="media-pick",
                                          bgcolor=BLUE, color="#FFFFFF",
                                          on_click=lambda e: picker.pick_files(allow_multiple=False)),
                        ft.Text("صور PNG/JPEG/WebP/GIF حتى 10MB، فيديو MP4/MOV حتى 200MB.",
                                size=11, color=MUTED)]),
                *([ft.ProgressBar(color=CYAN)] if api["busy"] else []),
                *([ft.Text(api["error"], size=12, color="#FF6B7A")] if api["error"] else []),
                *([ft.Text(api["status"], size=12, color=CYAN)] if api["status"] else []),
                *(rows or [box(ft.Text("مفيش ملفات لسه.", size=12, color=MUTED))])]

    # ---------- المتصفح الداخلي والمساعد ----------
    def browser_data():
        if state.get("browser") is None:
            stored = browser_store.load()
            state["browser"] = {
                "tabs": [{"url": HOME_PAGE, "title": "البداية", "web": None}],
                "active": 0, "address": HOME_PAGE, "answer": "", "busy": False,
                "page": {}, "note": "", "question": "", "draft": "",
                "favorites": stored.get("favorites", []),
                "history": stored.get("history", []),
                "show": "assistant", "engine": "unknown"}
        return state["browser"]

    def save_browser():
        data = browser_data()
        try:
            browser_store.save({"favorites": data["favorites"], "history": data["history"]})
        except OSError as error:
            notify("تعذر حفظ بيانات المتصفح: " + str(error))

    def active_tab():
        data = browser_data()
        return data["tabs"][data["active"]]

    def visit(url, page_title=""):
        data = browser_data()
        browser_store.add_visit(data, url, page_title, f"{datetime.now():%Y-%m-%d %H:%M}")
        save_browser()

    def navigate(url):
        data = browser_data()
        url = (url or "").strip()
        if not url:
            return
        if not url.startswith(("http://", "https://")):
            url = "https://" + url if "." in url else "https://www.google.com/search?q=" + quote(url)
        tab = active_tab()
        tab["url"] = url
        data["address"] = url
        data["page"] = {}
        if browser_window.is_open():
            try:
                browser_window.open_window(url)
            except (browser_window.WindowError, OSError) as error:
                data["note"] = f"مش قادر أحمّل الصفحة: {error}"
        visit(url, tab.get("title", ""))
        render()

    def open_link(url):
        """أي رابط من المساعدين يفتح جوه المتصفح الداخلي، مش في متصفح النظام."""
        data = browser_data()
        data["tabs"].append({"url": url, "title": url[:50], "web": None})
        data["active"] = len(data["tabs"]) - 1
        data["address"] = url
        state["view"] = "browser"
        try:
            browser_window.open_window(url)
            data["engine"] = "ok"
            data["note"] = "فتحت الرابط في المتصفح الداخلي"
        except Exception as error:
            data["note"] = f"المتصفح مش جاهز — الرابط في التاب: {error}"
        render()

    def open_outside(url=None):
        """بديل أخير لو محرك المتصفح نفسه مش متاح على الجهاز."""
        target = url or active_tab()["url"]
        try:
            page.launch_url(target)
        except Exception:
            notify("مش قادر أفتح المتصفح الخارجي")

    def link_buttons(text, prefix="link"):
        found = links_in(text)
        if not found:
            return []
        return [ft.Row([*[ft.TextButton(
            "افتح: " + (link.split("//")[-1].split("/")[0] + "/…"),
            data=f"{prefix}-{index}", icon=ft.Icons.OPEN_IN_BROWSER,
            on_click=lambda e, u=link: page.launch_url(u))
            for index, link in enumerate(found[:4])]],
            wrap=True)]

    def engine_status():
        """(نص الحالة، اللون) — بيتعرض في شاشة المتصفح بالحرف."""
        if not browser_window.available():
            return ("المحرك مش متاح: " + browser_window.problem()[0])[:300], "#FF6B7A"
        name = browser_window.engine_name()
        if browser_window.is_open():
            return f"المحرك: {name} — النافذة مفتوحة", GREEN
        return f"المحرك: {name} — النافذة مقفولة", "#FFC531"

    def open_engine(url=None):
        data = browser_data()
        target = url or active_tab()["url"]
        try:
            browser_window.open_window(target)
            data["engine"] = "ok"
            data["note"] = "فتحت نافذة المتصفح"
        except Exception as error:
            data["engine"] = "missing"
            data["note"] = (f"مش قادر أفتح نافذة المتصفح ({error}) — فتحت الصفحة "
                            "في متصفح النظام بدلاً منها")
            browser_window.log("open failed: %s" % error)
            open_outside(target)
        render()

    def close_engine():
        data = browser_data()
        browser_window.close_window()
        data["note"] = "قفلت نافذة المتصفح"
        render()

    def read_now():
        data = browser_data()
        try:
            page_data = browser_window.read_page()
            data["page"] = page_data
            data["engine"] = "ok"
            data["note"] = f"قرأت الصفحة: {(page_data.get('title') or '')[:60]}"
        except (browser_window.WindowError, OSError) as error:
            data["note"] = f"مش قادر أقرا الصفحة: {error}"
        render()

    def browser_stage(tab):
        opened = browser_window.is_open()
        text, color = engine_status()
        if not browser_window.available():
            body = panel("engine_card")(browser_window.problem(),
                                        browser_window.webview2_version(),
                                        open_outside)
        elif opened:
            body = ft.Column([
                ft.Icon(ft.Icons.CHECK_CIRCLE, color=GREEN, size=28),
                ft.Text("نافذة المتصفح مفتوحة", size=14, weight=ft.FontWeight.BOLD),
                ft.Text(tab["url"], size=11, color=MUTED, text_align=ft.TextAlign.CENTER),
                ft.Row([ft.ElevatedButton("اقرأ الصفحة", data="browser-read",
                                          bgcolor=PURPLE, color="#FFFFFF",
                                          on_click=lambda e: read_now()),
                        ft.ElevatedButton("أغلق النافذة", data="browser-close",
                                          bgcolor=CARD, on_click=lambda e: close_engine())],
                       alignment=ft.MainAxisAlignment.CENTER, wrap=True),
                ft.Text("المساعد بيقرا الصفحة من النافذة مباشرة (evaluate_js).",
                        size=10, color=MUTED)],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        else:
            body = ft.Column([
                ft.Icon(ft.Icons.PUBLIC, color=CYAN, size=28),
                ft.Text("افتح نافذة المتصفح", size=14, weight=ft.FontWeight.BOLD),
                ft.Text("نافذة WebView2 حقيقية، والمساعد يتحكم فيها من هنا.", size=11,
                        color=MUTED),
                ft.ElevatedButton("افتح المتصفح", icon=ft.Icons.OPEN_IN_NEW, data="browser-open",
                                  bgcolor=BLUE, color="#FFFFFF",
                                  on_click=lambda e: open_engine())],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        return ft.Container(body, expand=True, bgcolor=CARD, border_radius=12, padding=20)

    def tab_add(e=None, url=None):
        data = browser_data()
        data["tabs"].append({"url": url or HOME_PAGE, "title": "تبويب جديد", "web": None})
        data["active"] = len(data["tabs"]) - 1
        data["address"] = data["tabs"][-1]["url"]
        render()

    def tab_close(index):
        data = browser_data()
        if len(data["tabs"]) <= 1:
            notify("لا يمكن إغلاق التبويب الأخير")
            return
        data["tabs"].pop(index)
        data["active"] = max(0, min(data["active"], len(data["tabs"]) - 1))
        data["address"] = data["tabs"][data["active"]]["url"]
        render()

    def tab_pick(index):
        data = browser_data()
        data["active"] = index
        data["address"] = data["tabs"][index]["url"]
        data["page"] = {}
        render()

    def star(e=None):
        data = browser_data()
        tab = active_tab()
        browser_store.toggle_favorite(data, tab["url"], tab.get("title", ""))
        save_browser()
        notify("أُضيف إلى المفضلة" if browser_store.is_favorite(data, tab["url"])
               else "أُزيل من المفضلة")
        render()

    def current_page():
        """محتوى الصفحة من نافذة المتصفح إن كانت مفتوحة، وإلا قراءة من الشبكة."""
        data = browser_data()
        if browser_window.is_open():
            try:
                page_data = browser_window.read_page()
                if (page_data or {}).get("text"):
                    data["engine"] = "ok"
                    return page_data
            except (browser_window.WindowError, OSError):
                pass
        if data["page"] and data["page"].get("text"):
            return data["page"]
        return browser_page.fetch_page(active_tab()["url"])

    def ask_agent(question=""):
        data = browser_data()
        if data["busy"]:
            return
        data["busy"], data["answer"] = True, ""
        render()

        def work():
            try:
                page = current_page()
                if len((page or {}).get("text", "")) < 40:
                    raise browser_page.PageError("الصفحة رجعت فاضية")
                data["page"] = page
                result = router(TEXT).text(
                    ASSISTANT_SYSTEM,
                    [("user", browser_page.page_prompt(
                        page, question or "لخّص الصفحة في خمس نقاط عملية بالعربية."))])
                data["answer"] = f"{result.value}\n\n— {result.note}"
            except (ProviderError, browser_page.PageError, ValueError, OSError) as error:
                data["answer"] = f"مش قادر أقرا الصفحة دي — {error}"
            finally:
                data["busy"] = False
                render()

        page.run_thread(work)

    def do_action(kind, value, note):
        data = browser_data()
        if not browser_window.is_open():
            data["note"] = ("نافذة المتصفح مقفولة — افتحها الأول عشان أقدر أنفّذ في الصفحة.")
            render()
            return
        try:
            ok = (browser_window.fill_field(0, value) if kind == "fill"
                  else browser_window.click_text(value))
            data["note"] = note if ok else "مفيش حقل أو زر مطابق في الصفحة"
        except (browser_window.WindowError, OSError) as error:
            data["note"] = f"مش قادر أنفّذ في الصفحة: {error}"
        render()

    def fill_field(e=None):
        data = browser_data()
        text = (data["draft"] or "").strip()
        if not text:
            notify("اكتب النص أولاً")
            return
        do_action("fill", text, "أُرسل النص إلى أول حقل في الصفحة")

    def click_button(e=None):
        data = browser_data()
        target = (data["draft"] or "").strip()
        if not target:
            notify("اكتب نص الزر أو الرابط أولاً")
            return
        do_action("click", target, f"ضغطت على «{target}»")

    def browser_view():
        data = browser_data()
        tab = active_tab()
        favorites = data["favorites"]
        starred = browser_store.is_favorite(data, tab["url"])

        def tab_label(item):
            text = item.get("title") or ""
            if not text or text.startswith("http"):
                text = (item.get("url") or "").split("//")[-1].split("/")[0] or "البداية"
            return text[:40]

        tabs_row = ft.Row(
            [*[ft.Container(
                ft.Row([ft.Text(tab_label(t), size=11, max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS, expand=True),
                        ft.IconButton(ft.Icons.CLOSE, icon_size=14, data=f"tab-close-{i}",
                                      on_click=lambda e, i=i: tab_close(i))], spacing=0),
                data=f"tab-{i}", padding=ft.padding.symmetric(2, 8), border_radius=10,
                bgcolor=CARD if i == data["active"] else BG,
                border=ft.border.all(1, CYAN if i == data["active"] else LINE),
                on_click=lambda e, i=i: tab_pick(i))
              for i, t in enumerate(data["tabs"])],
            ft.IconButton(ft.Icons.ADD, icon_size=16, data="tab-add", on_click=tab_add)],
            scroll=ft.ScrollMode.AUTO, spacing=6)

        address = ft.TextField(value=data["address"], width=430, text_size=12,
                               data="browser-address",
                               on_submit=lambda e: navigate(e.control.value))
        bar = ft.Row([
            ft.ElevatedButton("الرئيسية", icon=ft.Icons.HOME, data="browser-home",
                              bgcolor=CARD, on_click=lambda e: go(0)),
            ft.IconButton(ft.Icons.ARROW_BACK, data="browser-back",
                          on_click=lambda e: (tab["web"].go_back() if tab.get("web") else None,
                                              render())),
            ft.IconButton(ft.Icons.ARROW_FORWARD, data="browser-forward",
                          on_click=lambda e: (tab["web"].go_forward() if tab.get("web") else None,
                                              render())),
            ft.IconButton(ft.Icons.REFRESH, data="browser-reload",
                          on_click=lambda e: (tab["web"].reload() if tab.get("web")
                                              else navigate(tab["url"]))),
            address,
            ft.IconButton(ft.Icons.OPEN_IN_NEW, data="browser-outside-bar", tooltip="افتح في متصفح النظام",
                          on_click=lambda e: open_outside()),
            ft.IconButton(ft.Icons.STAR if starred else ft.Icons.STAR_BORDER,
                          data="browser-star", on_click=star),
            ft.IconButton(ft.Icons.MENU, data="browser-side-toggle",
                          tooltip="المفضلة والسجل",
                          on_click=lambda e: (data.update(side=not data.get("side")), render())),
            ft.IconButton(ft.Icons.SMART_TOY, data="browser-assist-toggle",
                          tooltip="أدوات المساعد",
                          on_click=lambda e: (data.update(assist=not data.get("assist")),
                                              render())),
            ft.ElevatedButton("اذهب", data="browser-go", bgcolor=BLUE, color="#FFFFFF",
                              on_click=lambda e: navigate(address.value))])

        stage = browser_stage(tab)

        assistant_row = ft.Row([
            ft.ElevatedButton("لخّص الصفحة", data="agent-summary", bgcolor=PURPLE,
                              color="#FFFFFF", on_click=lambda e: ask_agent()),
            ft.ElevatedButton("اقترح رد", data="agent-reply", bgcolor=CARD,
                              on_click=lambda e: ask_agent(
                                  "اقترح رداً قصيراً مناسباً لهذه الصفحة، بالعربية، "
                                  "جاهزاً للنسخ.")),
            ft.TextField(hint_text="اسأل عن الصفحة...", data="agent-question", text_size=12,
                         width=240, value=data["question"],
                         on_change=lambda e: data.update(question=e.control.value or ""),
                         on_submit=lambda e: ask_agent(e.control.value)),
            ft.TextField(hint_text="نص للتصرف", data="agent-draft", text_size=12, width=170,
                         value=data["draft"],
                         on_change=lambda e: data.update(draft=e.control.value or "")),
            ft.TextButton("املأ أول حقل", data="agent-fill", on_click=fill_field),
            ft.TextButton("اضغط زراً", data="agent-click", on_click=click_button),
        ], wrap=True, spacing=6)
        for control in assistant_row.controls:  # إطفاء الأداة من المكتبة بيخفيها هنا
            if getattr(control, "text", None):
                control.visible = not panels.library_off("tool", control.text)
        assistant_row = [assistant_row] if data.get("assist") else []

        engine_text, engine_color = engine_status()
        return [
            ft.Row([title("المتصفح", ft.Icons.PUBLIC), ft.Container(expand=True),
                    ft.Text("●", size=11, color=engine_color),
                    ft.Text(engine_text, size=11, color=engine_color, data="browser-engine"),
                    *([ft.ProgressBar(color=PURPLE, width=90)] if data["busy"] else [])]),
            tabs_row,
            bar,
            panel("platform_strip")(),
            *assistant_row,
            *([ft.Text(data["note"], size=11, color=CYAN)] if data["note"] else []),
            *([box(ft.Text(data["answer"], size=12, selectable=True))] if data["answer"] else []),
            ft.Row([*([ft.Container(ft.Column([
                ft.Text("المفضلة", size=11, color=MUTED),
                *([ft.TextButton(item["title"], data=f"side-fav-{i}",
                                 on_click=lambda e, u=item["url"]: navigate(u))
                   for i, item in enumerate(favorites[:10])] or
                  [ft.Text("لا مفضلة بعد", size=10, color=MUTED)]),
                ft.Divider(height=1, color=LINE),
                ft.Text("آخر الصفحات", size=11, color=MUTED),
                *([ft.TextButton(item["title"], data=f"side-hist-{i}",
                                 on_click=lambda e, u=item["url"]: navigate(u))
                   for i, item in enumerate(data["history"][:12])] or
                  [ft.Text("مفيش سجل بعد", size=10, color=MUTED)]),
            ], spacing=2, scroll=ft.ScrollMode.AUTO, data="browser-side"),
                width=200, bgcolor=CARD, padding=10, border_radius=12)]
                   if data.get("side") else []),
                ft.Container(stage, expand=True)], spacing=8, height=580,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH),
        ]

    def open_ai(mode=None):
        if mode:
            state["ai"]["mode"] = mode
        state["view"] = "ai"
        render()

    def ai_view():
        ai = state["ai"]
        provider = page.client_storage.get("ai_provider") or (
            "claude" if page.client_storage.get("ai_key") else "gemini")
        key = page.client_storage.get(KEY_NAME[provider]) or (
            "local" if provider == "ollama" else None)

        def back(e):
            state["view"] = None
            render()

        head = ft.Row([ft.IconButton(ft.Icons.ARROW_BACK, on_click=back),
                       title("استوديو الذكاء الاصطناعي", ft.Icons.AUTO_AWESOME),
                       ft.Container(expand=True),
                       ft.TextButton("مزوّدي الذكاء", icon=ft.Icons.KEY, data="ai-providers",
                                     on_click=lambda e: open_providers())])
        modes = (("ideas", "أفكار"), ("caption", "وصف ووسوم"), ("prompt", "برومبت صورة/فيديو"),
                 ("image", "توليد صورة"), ("tools", "أدوات AI"), ("report", "تحليل أرقامي"))

        def set_mode(mode):
            ai["mode"] = mode
            ai["result"] = ai["error"] = ""
            render()

        def set_provider(name):
            page.client_storage.set("ai_provider", name)
            ai["edit_key"] = False
            render()

        def provider_row():
            if ai["mode"] in ("tools", "image"):
                return []
            return [ft.Row([
                ft.ElevatedButton(label, color="#FFFFFF", data="provider",
                                  bgcolor=BLUE if provider == name else CARD,
                                  on_click=lambda e, n=name: set_provider(n))
                for name, label in (("gemini", "Gemini (مجاني)"), ("claude", "Claude (مدفوع)"),
                                    *((n, i[0]) for n, i in COMPAT.items()
                                      if n != "ollama"
                                      or page.platform != ft.PagePlatform.ANDROID))], wrap=True)]

        def mode_row():
            return ft.Row([
                ft.ElevatedButton(name, color="#FFFFFF", on_click=lambda e, m=mode: set_mode(m),
                                  bgcolor=PURPLE if ai["mode"] == mode else CARD)
                for mode, name in modes], scroll=ft.ScrollMode.AUTO)

        if ai["mode"] == "image":
            return image_view(head, mode_row())
        if (not key or ai["edit_key"]) and ai["mode"] != "tools":
            field = ft.TextField(label=f"مفتاح {PROVIDER_NAME[provider]}", password=True,
                                 can_reveal_password=True)

            def save_key(e):
                value = (field.value or "").strip()
                if len(value) < 10:
                    notify("الصق المفتاح كاملاً")
                    return
                page.client_storage.set(KEY_NAME[provider], value)
                page.client_storage.set(f"ai_model_{provider}", (model_field.value or "").strip())
                ai["edit_key"] = False
                render()

            default_model = {"gemini": "gemini-flash-latest", "claude": AI_MODEL}.get(
                provider) or COMPAT[provider][2]
            model_field = ft.TextField(
                label="اسم النموذج (اختياري)", hint_text=default_model, data="ai-model",
                value=page.client_storage.get(f"ai_model_{provider}") or "", text_size=12)
            about, site, url = {
                "gemini": ("أنشئ مفتاحاً مجانياً من Google AI Studio (يلزم حساب Google) ثم الصقه هنا. "
                           "في الخطة المجانية قد تستخدم Google المحتوى لتحسين خدماتها، فلا ترسل "
                           "معلومات خاصة.", "فتح aistudio.google.com", "https://aistudio.google.com/apikey"),
                "claude": ("أنشئ مفتاحاً من console.anthropic.com وأضف رصيداً صغيراً ثم الصقه هنا. "
                           "كل طلب يخصم من رصيدك.", "فتح console.anthropic.com",
                           "https://console.anthropic.com/settings/keys"),
            }.get(provider) or (
                f"أنشئ مفتاح API من موقع {PROVIDER_NAME[provider]} وفعّل الدفع أو الرصيد "
                "إن طُلب ذلك، ثم الصقه هنا.", f"فتح {COMPAT[provider][3]}", COMPAT[provider][4])
            return [head, mode_row(), *provider_row(), box(ft.Column([
                ft.Text(about + " يُحفظ المفتاح على هاتفك دون تشفير.", size=12),
                ft.TextButton(site, icon=ft.Icons.OPEN_IN_NEW,
                              on_click=lambda e: page.launch_url(url)),
                field, model_field,
                ft.ElevatedButton("حفظ المفتاح", data="ai-key", bgcolor=BLUE, color="#FFFFFF",
                                  on_click=save_key)]))]

        def set_text(e):
            ai["text"] = e.control.value or ""

        def set_platform(e):
            ai["platform"] = e.control.value or ""

        def set_kind(e):
            ai["kind"] = e.control.value or "صورة"

        def set_tool(e):
            ai["tool"] = e.control.value or ""

        def set_language(e):
            ai["language"] = e.control.value or "العربية"

        def generate(e):
            mode = ai["mode"]
            if ai["busy"]:
                return
            if mode in ("ideas", "caption", "prompt") and not ai["text"].strip():
                notify("اكتب الموضوع أو الفكرة أولاً")
                return
            numbers = report_text(accounts, stats, history) + "\n" + "\n".join(
                weekly_summary(accounts, stats, history))
            prompt = ai_prompt(mode, ai["text"].strip(),
                               ALL[ai["platform"]][1] if ai["platform"] else "",
                               ai["language"], numbers, ai["kind"], ai["tool"])
            ai["busy"], ai["error"] = True, ""
            render()

            def work():
                try:
                    ai["result"] = ai_request(key, AI_SYSTEM, prompt, provider, model=model_of(provider))
                except ValueError as error:
                    ai["error"] = str(error)
                finally:
                    ai["busy"] = False
                    render()

            page.run_thread(work)

        def save_result(e):
            first = next((x.strip("#*- ") for x in ai["result"].splitlines() if x.strip("#*- ")),
                         ai["text"])
            posts.append({"id": max((p["id"] for p in posts), default=0) + 1,
                          "profile": active_user(),
                          "title": first[:60], "text": ai["result"],
                          "platform": ai["platform"], "date": "", "status": "فكرة"})
            page.client_storage.set("posts", posts)
            notify("حُفظ في مركز المحتوى")

        def copy_result(e):
            page.set_clipboard(ai["result"])
            notify("تم النسخ")

        def change_key(e):
            ai["edit_key"] = True
            render()

        bases = list(dict.fromkeys(base(k) for k in user_keys()))
        items = [head, mode_row(), *provider_row()]
        if ai["mode"] == "tools":
            rows = ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

            def fill():
                query = ai["query"]
                rows.controls = []
                for group, tools in AI_TOOLS.items():
                    found = [t for t in tools if (query in t[0].lower() or query in t[2])
                             and ai["price"] in ("الكل", t[3])]
                    if found:
                        rows.controls.append(ft.Text(group, size=15, color=CYAN,
                                                     weight=ft.FontWeight.BOLD))
                        rows.controls += [box(ft.Row([
                            ft.Column([ft.Row([
                                ft.Text(name, weight=ft.FontWeight.BOLD),
                                ft.Container(ft.Text(price, size=10, color="#000000",
                                                     weight=ft.FontWeight.BOLD),
                                             bgcolor=PRICE_COLOR[price], border_radius=8,
                                             padding=ft.padding.symmetric(2, 8))],
                                wrap=True, spacing=8),
                                ft.Text(note, size=11, color=MUTED)],
                                spacing=0, expand=True),
                            ft.ElevatedButton("فتح", data="tool",
                                              on_click=lambda e, u=url: page.launch_url(u))]))
                            for name, url, note, price in found]

            def search(e):
                ai["query"] = (e.control.value or "").lower().strip()
                fill()
                page.update()

            fill()
            items.append(ft.TextField(hint_text="بحث عن أداة...", prefix_icon=ft.Icons.SEARCH,
                                      value=ai["query"], on_change=search, border_radius=14))
            def set_price(value):
                ai["price"] = value
                render()

            items.append(ft.Row([
                ft.ElevatedButton(name, color="#FFFFFF", data="price",
                                  bgcolor=PURPLE if ai["price"] == name else CARD,
                                  on_click=lambda e, n=name: set_price(n))
                for name in ("الكل", FREE, MIXED, PAID)], scroll=ft.ScrollMode.AUTO))
            items.append(ft.Text("«مجاني + مدفوع» يعني خطة مجانية محدودة وباقات مدفوعة. التسعير حسب "
                                 "معلوماتي وقد يتغير، فراجع موقع الأداة. بعضها غير متاح في كل الدول.",
                                 size=11, color=MUTED))
            items.append(rows)
            return items
        if ai["mode"] != "report":
            items.append(ft.TextField(
                label={"ideas": "الموضوع", "prompt": "فكرة الصورة أو الفيديو"}.get(ai["mode"], "الفكرة"),
                data="ai-input",
                multiline=True, min_lines=2, max_lines=5, value=ai["text"], on_change=set_text))
            row = [ft.Dropdown(label="المنصة", value=ai["platform"], expand=1,
                               on_change=set_platform,
                               options=[ft.dropdown.Option(key="", text="أي منصة")]
                               + [ft.dropdown.Option(key=b, text=ALL[b][1]) for b in bases])]
            if ai["mode"] == "prompt":
                row = [ft.Dropdown(label="النوع", value=ai["kind"], expand=1, on_change=set_kind,
                                   options=[ft.dropdown.Option("صورة"), ft.dropdown.Option("فيديو")]),
                       ft.Dropdown(label="الأداة", value=ai["tool"], expand=2, on_change=set_tool,
                                   options=[ft.dropdown.Option(key="", text="أي أداة")]
                                   + [ft.dropdown.Option(name) for group in ("صور", "فيديو")
                                      for name, *_ in AI_TOOLS[group]])]
            if ai["mode"] == "caption":
                row.append(ft.Dropdown(label="اللغة", value=ai["language"], expand=1,
                                       on_change=set_language,
                                       options=[ft.dropdown.Option("العربية"),
                                                ft.dropdown.Option("English")]))
            items.append(ft.Row(row))
        else:
            items.append(ft.Text("سيُرسل ملخص أرقام حساباتك (الأسماء والأعداد) إلى "
                                 f"{PROVIDER_NAME[provider]} لتحليله.", size=12, color=MUTED))
        items.append(ft.ElevatedButton(
            "جاري الكتابة..." if ai["busy"] else "ولّد", icon=ft.Icons.AUTO_AWESOME, data="ai-go",
            bgcolor=BLUE, color="#FFFFFF", disabled=ai["busy"], on_click=generate))
        if ai["error"]:
            items.append(ft.Text(ai["error"], color="#FF6B7A"))
        if ai["result"]:
            items.append(box(ft.Text(ai["result"], selectable=True)))
            items.append(ft.Row([
                ft.ElevatedButton("نسخ", icon=ft.Icons.COPY, on_click=copy_result),
                ft.ElevatedButton("حفظ في المحتوى", icon=ft.Icons.SAVE, data="ai-save",
                                  on_click=save_result),
                *([ft.ElevatedButton(f"افتح {ai['tool']}", icon=ft.Icons.OPEN_IN_NEW,
                                     data="ai-open",
                                     on_click=lambda e: page.launch_url(TOOL_URL[ai["tool"]]))]
                  if ai["mode"] == "prompt" and ai["tool"] in TOOL_URL else [])], wrap=True))
        items.append(ft.TextButton("تغيير المفتاح", on_click=change_key))
        return items

    def content_tab():
        today = str(date.today())
        week_end = str(date.today() + timedelta(days=7))
        coming = [p for p in mine(posts) if p["status"] == "مجدول" and today <= p["date"] <= week_end]
        late = [p for p in mine(posts) if p["status"] == "مجدول" and p["date"] and p["date"] < today]
        items = [
            user_bar(),
            title("مركز المحتوى", ft.Icons.EDIT_NOTE),
            ft.ElevatedButton("منشور جديد", icon=ft.Icons.ADD, bgcolor=BLUE, color="#FFFFFF",
                              on_click=lambda e: edit_post(None)),
            ft.ElevatedButton("نشر على المنصات", icon=ft.Icons.SEND, data="open-publish",
                              on_click=lambda e: open_publish()),
            ft.ElevatedButton("استوديو الذكاء الاصطناعي", icon=ft.Icons.AUTO_AWESOME, data="ai",
                              on_click=lambda e: open_ai()),
            ft.ElevatedButton("قائمة أدوات الذكاء الاصطناعي", icon=ft.Icons.APPS, data="ai-tools",
                              on_click=lambda e: open_ai("tools")),
            ft.ElevatedButton("المساعدون", icon=ft.Icons.GROUPS, data="open-agents",
                              on_click=lambda e: open_agents()),
            *([ft.Row([ft.ElevatedButton("صندوق الوارد", icon=ft.Icons.FORUM, data="open-inbox",
                                        on_click=lambda e: open_inbox()),
                       ft.ElevatedButton("الإحصائيات", icon=ft.Icons.INSIGHTS, data="open-stats",
                                        on_click=lambda e: open_stats()),
                       ft.ElevatedButton("مكتبة الميديا", icon=ft.Icons.PERM_MEDIA,
                                        data="open-media", on_click=lambda e: open_media())],
                      wrap=True)] if api_base() else []),
            ft.Row([
                ft.ElevatedButton(
                    name, color="#FFFFFF", bgcolor=PURPLE if state["post_filter"] == name else CARD,
                    on_click=lambda e, name=name: (state.update(post_filter=name), render()))
                for name in ("الكل", *POST_STATUS)], scroll=ft.ScrollMode.AUTO),
        ]
        if api_base():
            api = api_state()
            if api_on() and not api["posts"] and not api["busy"] and not api.get("asked"):
                api["asked"] = True
                page.run_thread(lambda: api_load("posts"))
            items += api_posts_block()
        if posts:
            note = f"مجدول خلال 7 أيام: {len(coming)}"
            if late:
                note += f" · متأخر: {len(late)}"
            items.append(ft.Text(note, size=12, color="#FFB020" if late else MUTED))
        shown = [p for p in sort_posts(mine(posts))
                 if state["post_filter"] in ("الكل", p["status"])]
        for post in shown:
            overdue = post["status"] == "مجدول" and post["date"] and post["date"] < today
            meta = " · ".join(x for x in (
                post["status"], ALL[post["platform"]][1] if post["platform"] else "",
                post["date"]) if x)
            items.append(box(ft.Column([
                ft.Text(post["title"], size=16, weight=ft.FontWeight.BOLD),
                ft.Text(meta, size=11, color="#FFB020" if overdue else MUTED),
                ft.Text(post["text"], size=12, max_lines=3, overflow=ft.TextOverflow.ELLIPSIS),
                *([ft.Image(src=post["image"], width=140, fit=ft.ImageFit.CONTAIN,
                            border_radius=12)]
                  if post.get("image") and os.path.exists(post["image"]) else []),
                *([ft.Row([ft.Icon(ft.Icons.MOVIE, color=CYAN, size=20),
                           ft.Text(os.path.basename(post["video"]), size=11, color=MUTED),
                           ft.TextButton("افتح", data=f"post-video-{post['id']}",
                                         on_click=lambda e, p=post: page.launch_url("file://" + p["video"].replace("\\", "/")))])]
                  if post.get("video") and os.path.exists(post["video"]) else []),
                ft.Row([
                    ft.ElevatedButton("تعديل", on_click=lambda e, p=post: edit_post(p)),
                    ft.ElevatedButton("نسخ", on_click=lambda e, p=post: copy_post(p)),
                    *([ft.ElevatedButton("تم النشر", on_click=lambda e, p=post: publish_post(p))]
                      if post["status"] != "منشور" else []),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, on_click=lambda e, p=post: delete_post(p)),
                ], wrap=True),
            ])))
        if not shown:
            items.append(ft.Text("لا توجد منشورات هنا. اكتب أفكارك وخطط مواعيد النشر.", color=MUTED))
        return items

    def check_update(manual):
        desktop = page.platform != ft.PagePlatform.ANDROID
        if desktop and not manual and page.client_storage.get("auto_update") is False:
            return

        def work():
            try:
                found = find_desktop_update(BUILD) if desktop else find_update(BUILD)
            except (ValueError, KeyError, TypeError, httpx.HTTPError):
                if manual:
                    notify("تعذر التحقق من التحديثات")
                return
            if not found:
                if manual:
                    notify("لديك أحدث إصدار")
                return
            number, url = found
            if desktop:
                desktop_update_dialog(number, url, not manual)
                return
            dialog = ft.AlertDialog(
                bgcolor=CARD, title=ft.Text(f"إصدار جديد {number}", rtl=True),
                content=ft.Text("سيُنزَّل الملف، ثم اضغط عليه للتثبيت", rtl=True),
                actions=[
                    ft.TextButton("لاحقاً", on_click=lambda e: page.close(dialog)),
                    ft.ElevatedButton("تنزيل", on_click=lambda e: page.launch_url(url)),
                ])
            page.open(dialog)

        page.run_thread(work)

    def desktop_update_dialog(number, url, automatic):
        status = ft.Text("سيُنزَّل التحديث ويُعاد تشغيل التطبيق. بياناتك تبقى كما هي.",
                         rtl=True)
        install_button = ft.ElevatedButton("تحديث الآن", data="update-now", bgcolor=BLUE,
                                           color="#FFFFFF")
        dialog = ft.AlertDialog(
            bgcolor=CARD, title=ft.Text(f"إصدار جديد {number}", rtl=True), content=status,
            actions=[ft.TextButton("لاحقاً", on_click=lambda e: page.close(dialog)),
                     install_button])

        def install(e=None):
            install_button.disabled = True
            page.update()

            def run():
                try:
                    def progress(text):
                        status.value = text
                        page.update()
                    install_desktop_update(url, progress)
                except (ValueError, OSError, zipfile.BadZipFile) as error:
                    status.value = str(error) or "فشل التحديث"
                    install_button.disabled = False
                    page.update()
                    return
                status.value = "سيُعاد التشغيل الآن..."
                page.update()
                page.window.destroy()

            page.run_thread(run)

        install_button.on_click = install
        page.open(dialog)
        if automatic:
            install()

    def platform_card(key):
        name, arabic = ALL[key][0], ALL[key][1]
        about = ALL[key][2] or next((head for head, keys in CATEGORIES.items() if key in keys), "")
        own = [k for k in user_keys() if base(k) == key]
        linked = bool(own)
        head = ft.Row([
            badge(key, 38),
            ft.Column([
                ft.Text(name, size=13, weight=ft.FontWeight.BOLD, max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS),
                ft.Text(arabic if arabic != name else "", size=11, color=MUTED, max_lines=1),
            ], spacing=0, expand=True),
        ], spacing=8)
        if key in POPULAR:
            head.controls.append(ft.Icon(ft.Icons.STAR, color="#FFC531", size=16))
        more = [ft.TextButton("+ حساب آخر", data="more",
                              on_click=lambda e: connect(next_key(accounts, key)))
                ] if linked and key in AUTO else []
        return box(ft.Column([
            head,
            ft.Text(about, size=11, color=MUTED, max_lines=1),
            ft.ElevatedButton(
                (f"مربوط · {len(own)} حسابات" if len(own) > 1 else "مربوط · التفاصيل")
                if linked else ("ربط الحساب" if key in RELIABLE else "ربط تجريبي"),
                icon=ft.Icons.CHECK if linked else ft.Icons.LINK, data="card",
                color="#FFFFFF", bgcolor="#14503F" if linked else (BLUE if key in RELIABLE else PURPLE),
                width=200, disabled=not (linked or key in AUTO),
                on_click=lambda e: show(own[0]) if linked else connect(key)),
            *more,
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER))

    def index():
        cards = ft.Column(spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        def fill():
            q = state["query"]
            keys = [k for k in (POPULAR if state["popular"] else ALL)
                    if (q in ALL[k][0].lower() or q in ALL[k][1])
                    and (state["filter"] == "all"
                         or any(base(a) == k for a in accounts) == (state["filter"] == "linked"))]
            cards.controls = pairs([platform_card(k) for k in keys]) or [
                ft.Text("لا توجد نتائج", color=MUTED)]

        def search(e):
            state["query"] = e.control.value.lower().strip()
            fill()
            page.update()

        def pick(name, value):
            state[name] = value
            render()

        def option(text, name, value, expand=None, data=None):
            return ft.ElevatedButton(
                text, expand=expand, data=data, color="#FFFFFF",
                bgcolor=PURPLE if state[name] == value else CARD,
                on_click=lambda e: pick(name, value))

        fill()
        return [
            ft.Text("فهرس المنصات", size=24, weight=ft.FontWeight.BOLD,
                    text_align=ft.TextAlign.CENTER),
            ft.Row([option("الأكثر استخداماً", "popular", True, 1),
                    option("جميع المنصات", "popular", False, 1, "all")]),
            ft.Row([option("الكل", "filter", "all"), option("مربوط", "filter", "linked"),
                    option("غير مربوط", "filter", "unlinked")]),
            ft.TextField(hint_text="بحث عن منصة...", prefix_icon=ft.Icons.SEARCH,
                         value=state["query"], on_change=search, border_radius=14),
            cards,
        ]

    def settings():
        def clear(e):
            for name, data in (("accounts", accounts), ("stats", stats), ("history", history)):
                data.clear()
                page.client_storage.remove(name)
            goals.clear()
            page.client_storage.remove("goals")
            income.clear()
            page.client_storage.remove("income")
            posts.clear()
            page.client_storage.remove("posts")
            for stored in (*KEY_NAME.values(), "ai_provider", "pub_log", "layout",
                           *(f"pub_{k}" for k in publishers()), "custom_plugins",
                           "ai_pin", "ai_order", "api_base",
                           *(f"ai_model_{p}" for p in KEY_NAME)):
                page.client_storage.remove(stored)
            errors.clear()
            hidden.clear()
            page.client_storage.remove("hidden")
            notify("تم حذف كل البيانات من الجهاز")
            render()

        return [
            title("الإعدادات", ft.Icons.SETTINGS),
            box(ft.Text("المفاتيح تُحفظ على هذا الهاتف فقط (دون تشفير)، "
                        "وتُرسل إلى منصتها عند التحديث.")),
            box(ft.Text("YouTube وTikTok وPinterest: يكفي اسم الحساب. مفتاح YouTube اختياري لإعجابات وتعليقات الفيديوهات\n\n"
                        "Telegram: اكتب رابط قناتك العامة فقط\n\n"
                        "Facebook وInstagram: أنشئ تطبيقاً في developers.facebook.com "
                        "واستخرج رمز الوصول (قد تنتهي صلاحيته فتحتاج لتجديده)",
                        selectable=True)),
            ft.ElevatedButton("تحديث الأرقام", icon=ft.Icons.REFRESH, on_click=refresh),
            *([ft.ElevatedButton(
                "التحويل إلى حساباتي" if state["mode"] == "shared" else "متابعة عجائب البحر",
                icon=ft.Icons.SWAP_HORIZ,
                on_click=lambda e: choose("own" if state["mode"] == "shared" else "shared"))]
              if SHARED_OPTION else []),
            ft.ElevatedButton("الإضافات", icon=ft.Icons.EXTENSION, data="open-plugins",
                              on_click=lambda e: open_plugins()),
            ft.ElevatedButton("مزوّدي الذكاء", icon=ft.Icons.KEY, data="open-providers",
                              on_click=lambda e: open_providers()),
            ft.Text("الباك اند (اختياري)", weight=ft.FontWeight.BOLD),
            ft.TextField(label="عنوان الباك اند", data="api-base", text_size=12,
                         value=page.client_storage.get("api_base") or "",
                         hint_text="https://api.example.com",
                         on_change=lambda e: page.client_storage.set(
                             "api_base", api_client.clean_base(e.control.value))),
            ft.Text("فاضي: النشر يمشي مباشرة من الجهاز لكل منصة. محدد: النشر والجدولة "
                    "يمشوا على الباك اند.", size=11, color=MUTED),
            ft.Text("جلسات المتصفح محفوظة في بروفايل WebView2 على الجهاز، "
                    "وتسجيل الدخول بيحصل جوه الصفحة نفسها.", size=11, color=MUTED),
            *([ft.Row([ft.Text(f"مسجّل دخول: {api_state()['email']}", size=12, color=GREEN),
                       ft.TextButton("خروج", data="api-signout",
                                     on_click=lambda e: api_sign_out())], wrap=True)]
              if api_state()["token"] else [
                  ft.TextField(label="الإيميل", data="api-mail", text_size=12,
                               value=api_state()["mail"],
                               on_change=lambda e: api_state().__setitem__(
                                   "mail", e.control.value or "")),
                  ft.TextField(label="الباسورد", data="api-password", text_size=12,
                               password=True, can_reveal_password=True,
                               value=api_state()["password"],
                               on_change=lambda e: api_state().__setitem__(
                                   "password", e.control.value or "")),
                  ft.Row([ft.ElevatedButton("دخول", data="api-login", bgcolor=BLUE,
                                            color="#FFFFFF",
                                            on_click=lambda e: api_sign(False)),
                          ft.TextButton("تسجيل جديد", data="api-register",
                                        on_click=lambda e: api_sign(True))], wrap=True),
                  *([ft.Text(api_state()["error"], size=11, color="#FF6B7A")]
                    if api_state()["error"] else [])]),
            ft.Text("شكل الشاشة الرئيسية", weight=ft.FontWeight.BOLD),
            ft.Row([ft.ElevatedButton(
                label, data=f"layout-{name}", color="#FFFFFF",
                bgcolor=BLUE if layout_name() == name else CARD,
                on_click=lambda e, n=name: (page.client_storage.set("layout", n), render()))
                for name, label in (("classic", "الكلاسيكية"), ("hub", "المركز"),
                                    ("panel", "اللوحة"))], wrap=True),
            ft.ElevatedButton("تحقق من التحديثات", icon=ft.Icons.SYSTEM_UPDATE,
                              on_click=lambda e: check_update(True)),
            *([ft.Switch(label="تحديث تلقائي عند فتح التطبيق", data="auto-update",
                         value=page.client_storage.get("auto_update") is not False,
                         on_change=lambda e: page.client_storage.set(
                             "auto_update", bool(e.control.value)))]
              if page.platform != ft.PagePlatform.ANDROID else []),
            ft.Text(f"الإصدار {BUILD}", size=12, color=MUTED),
            ft.ElevatedButton("حذف كل البيانات", icon=ft.Icons.DELETE, on_click=clear),
        ]

    def layout_name():
        return page.client_storage.get("layout") or "classic"

    def home():
        name = layout_name()
        body = {"hub": home_hub, "panel": home_panel}.get(name, home_classic)()
        if desktop and name != "hub":  # الأرقام في عمود، ومحادثة المساعدين على اليسار
            body = [ft.Row([ft.Container(ft.Column(body, spacing=10), expand=3),
                            ft.Container(panel("home_chat")(), width=370)], spacing=10,
                           vertical_alignment=ft.CrossAxisAlignment.START)]
        return [user_bar(), panel("status_line")(), *body]

    def post_state(key):
        """حالة آخر منشور للمنصة: (النص، اللون)."""
        own = [p for p in mine(posts) if p.get("platform") == base(key)]
        today_text = str(date.today())
        if any(p["status"] == "مجدول" and p["date"] >= today_text for p in own):
            return "مجدول", "#FFC531"
        if any(p["status"] == "منشور" for p in own):
            return "منشور", GREEN
        if own:
            return "مسودة", "#4C8DFF"
        return "", MUTED

    def home_hub():
        linked = user_keys()
        compact = not desktop
        width, height = (340, 380) if compact else (600, 440)
        node_w, node_h = (104, 50) if compact else (136, 58)
        cx, cy = width / 2, height / 2
        shown = linked[:8]
        lines, nodes = [], []
        for i, key in enumerate(shown):
            angle = -math.pi / 2 + 2 * math.pi * i / max(len(shown), 1)
            rx, ry = (width - node_w) / 2, (height - node_h) / 2
            x, y = cx + rx * math.cos(angle), cy + ry * math.sin(angle)
            lines.append(cv.Line(cx, cy, x, y, paint=ft.Paint(
                color="#1C8C68", stroke_width=1.5, style=ft.PaintingStyle.STROKE)))
            label, color = post_state(key)
            nodes.append(ft.Container(
                ft.Column([
                    ft.Row([badge(key, 26), ft.Text(
                        account_name(key, accounts.get(key), True), size=11,
                        weight=ft.FontWeight.BOLD, max_lines=1, expand=True,
                        overflow=ft.TextOverflow.ELLIPSIS)], spacing=6),
                    ft.Text(label or "—", size=10, color=color)],
                    spacing=2, tight=True),
                left=x - node_w / 2, top=y - node_h / 2, width=node_w, height=node_h,
                bgcolor=CARD, border=ft.border.all(1, "#1B3A44"), border_radius=14,
                padding=8, data=f"hub-node-{key}", on_click=lambda e, k=key: show(k)))
        radius = 44 if compact else 64
        center = ft.Container(
            ft.Column([ft.Icon(ft.Icons.AUTO_AWESOME, color=CYAN, size=26),
                       ft.Text("عداد المنصات", size=12 if compact else 15,
                               weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)],
                      alignment=ft.MainAxisAlignment.CENTER,
                      horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2),
            left=cx - radius, top=cy - radius, width=radius * 2, height=radius * 2,
            border_radius=radius, border=ft.border.all(2, "#19D3A0"), bgcolor="#0C2A33",
            data="hub-center")
        hub = ft.Stack([cv.Canvas(lines, width=width, height=height), center, *nodes],
                       width=width, height=height)
        if not shown:
            hub = box(ft.Column([
                ft.Text("اربط حساباتك لتظهر هنا حول المركز.", color=MUTED),
                ft.ElevatedButton("ربط منصة", bgcolor=BLUE, color="#FFFFFF",
                                  on_click=lambda e: go(TAB["index"]))]))

        def tile(label, value):
            return box(ft.Column([ft.Text(label, size=11, color=MUTED),
                                  ft.Text(f"{value:,}" if value is not None else "—", size=20,
                                          weight=ft.FontWeight.BOLD)], spacing=0))

        counts = {name: sum(1 for p in mine(posts) if p["status"] == name) for name in POST_STATUS}
        palette = {"منشور": GREEN, "مجدول": "#FFC531", "فكرة": "#4C8DFF"}
        sections = [ft.PieChartSection(counts[n], color=palette[n], radius=22, title="")
                    for n in POST_STATUS if counts[n]]
        donut = ft.PieChart(sections=sections, sections_space=2, center_space_radius=34,
                            width=120, height=120) if sections else ft.Text(
            "لا منشورات بعد", size=12, color=MUTED)
        legend = ft.Column([ft.Row([ft.Container(width=10, height=10, bgcolor=palette[n],
                                                 border_radius=5),
                                    ft.Text(f"{n}: {counts[n]}", size=12)])
                            for n in POST_STATUS], spacing=4)
        events = [(x["time"], "نُشر على " + "، ".join(x["to"]), x["text"])
                  for x in (page.client_storage.get("pub_log") or [])]
        events += [(p.get("date") or "", f"{p['status']} · "
                    f"{ALL[p['platform']][1] if p.get('platform') in ALL else 'عام'}",
                    p["title"]) for p in mine(posts)]
        events = sorted(events, key=lambda x: x[0], reverse=True)[:5]
        activity = ft.Column([ft.Column([ft.Text(a, size=12, weight=ft.FontWeight.BOLD),
                                         ft.Text(f"{b} · {t}", size=11, color=MUTED, max_lines=1)],
                                        spacing=0) for t, a, b in events] or [
            ft.Text("لا نشاط بعد", size=12, color=MUTED)], spacing=8)

        insights = []
        gains = [(follower_delta(history, k, 7), k) for k in linked]
        gains = [(v, k) for v, k in gains if v]
        if gains:
            v, k = max(gains)
            insights.append(f"أكثر منصة نمواً هذا الأسبوع: {account_name(k, accounts[k], True)} ({v:+,})")
        week_end = str(date.today() + timedelta(days=7))
        coming = [p for p in mine(posts) if p["status"] == "مجدول" and str(date.today()) <= p["date"] <= week_end]
        insights.append(f"لديك {len(coming)} منشورات مجدولة هذا الأسبوع")
        stale = [k for k in linked if k in errors]
        if stale:
            insights.append(f"{len(stale)} حسابات قراءتها غير مباشرة، حدّثها لاحقاً")
        insight_row = ft.Row([box(ft.Text(t, size=12)) for t in insights], wrap=True,
                             spacing=8)

        side = ft.Column([
            ft.Row([ft.Container(tile("المتابعون", total(u_stats(), "followers")), expand=1),
                    ft.Container(tile("المشاهدات", total(u_stats(), "views")), expand=1)]),
            ft.Row([ft.Container(tile("الإعجابات", total(u_stats(), "likes")), expand=1),
                    ft.Container(tile("المنشورات", total(u_stats(), "posts")), expand=1)]),
            box(ft.Column([title("حالة المحتوى", ft.Icons.DONUT_LARGE),
                           ft.Row([donut, legend], alignment=ft.MainAxisAlignment.SPACE_AROUND)])),
            box(ft.Column([title("آخر النشاط", ft.Icons.HISTORY), activity])),
        ], spacing=10)
        head = ft.Row([
            ft.Column([ft.Text("أهلاً بعودتك", size=22, weight=ft.FontWeight.BOLD),
                       ft.Text(f"آخر تحديث: {state['updated'] or '—'}", size=11, color=MUTED)],
                      spacing=0, expand=True),
            ft.IconButton(ft.Icons.REFRESH, on_click=refresh),
            ft.ElevatedButton("منشور جديد", icon=ft.Icons.ADD, data="hub-new", bgcolor=GREEN,
                              color="#04251A", on_click=lambda e: open_publish())])
        center_hub = ft.Row([hub], alignment=ft.MainAxisAlignment.CENTER)
        main_area = (ft.Row([ft.Column([center_hub], expand=3,
                                       horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                             ft.Container(side, expand=2)],
                            vertical_alignment=ft.CrossAxisAlignment.START)
                     if desktop else ft.Column([center_hub, side]))
        return [head, main_area,
                box(ft.Column([title("رؤى سريعة", ft.Icons.LIGHTBULB), insight_row]))]

    def home_panel():
        linked = user_keys()
        today_text = str(date.today())
        month = today_text[:7]
        month_income = [x for x in income if x["date"].startswith(month)]
        change = growth(history, date.today())

        def set_days(n):
            state["panel_days"] = n
            render()

        def gradient_card(label, value, note, icon, colors, data):
            return ft.Container(
                ft.Column([
                    ft.Icon(icon, color="#FFFFFF", size=28),
                    ft.Text(value, size=26, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                    ft.Text(label, size=12, color="#FFFFFF"),
                    ft.Text(note or " ", size=11, color="#D6FFE8")],
                    spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                gradient=ft.LinearGradient(begin=ft.alignment.top_right,
                                           end=ft.alignment.bottom_left, colors=colors),
                border_radius=18, padding=14, data=data)

        followers_note = "" if change is None else (
            f"{'↑' if change >= 0 else '↓'} {abs(change):.1f}% خلال 30 يوم")
        cards = [
            gradient_card("إجمالي المتابعين", short(total(u_stats(), "followers")), followers_note,
                          ft.Icons.GROUPS, ["#06348F", "#0A6CFF"], "panel-card-followers"),
            gradient_card("إجمالي الإعجابات", short(total(u_stats(), "likes")), "",
                          ft.Icons.THUMB_UP, ["#5B12B8", "#8B2CF5"], "panel-card-likes"),
            gradient_card("إجمالي التعليقات", short(total(u_stats(), "comments")), "",
                          ft.Icons.CHAT_BUBBLE, ["#06603F", "#10A86C"], "panel-card-comments"),
            gradient_card("الدخل هذا الشهر",
                          f"{sum(x['amount'] for x in month_income):,.2f}" if month_income else "—",
                          f"{len(month_income)} عملية" if month_income else "من متتبع الدخل",
                          ft.Icons.PAYMENTS, ["#9A5200", "#E58A00"], "panel-card-income"),
        ]

        strip = box(ft.Row([
            *[ft.Container(ft.Column([dot_badge(k, 40), ft.Text(
                account_name(k, accounts.get(k)), size=10, max_lines=1, width=64,
                text_align=ft.TextAlign.CENTER, overflow=ft.TextOverflow.ELLIPSIS)],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2),
                data=f"panel-acc-{k}", on_click=lambda e, k=k: show(k)) for k in linked],
            ft.IconButton(ft.Icons.ADD, bgcolor=CARD, data="panel-add",
                          on_click=lambda e: go(TAB["index"]))],
            scroll=ft.ScrollMode.AUTO, spacing=14))

        chart_box = box(ft.Column([
            ft.Row([title("أداء الحسابات", ft.Icons.SHOW_CHART),
                    ft.Row([ft.TextButton(f"{n} يوم", data=f"panel-days-{n}",
                                          style=ft.ButtonStyle(
                                              color=CYAN if state["panel_days"] == n else MUTED),
                                          on_click=lambda e, n=n: set_days(n))
                            for n in (7, 30, 90)], spacing=0)],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True),
            chart(days_back=state["panel_days"])]))

        coming = sorted((p for p in mine(posts) if p["status"] == "مجدول" and p["date"] >= today_text
                         and p["date"]), key=lambda p: (p["date"], p["id"]))[:3]
        upcoming_box = box(ft.Column([
            title("المنشورات القادمة", ft.Icons.EVENT),
            *([ft.Column([ft.Text(p["title"], weight=ft.FontWeight.BOLD, max_lines=2),
                          ft.Text(f"{p['date']} · " + (ALL[p["platform"]][1]
                                                      if p.get("platform") in ALL else "عام"),
                                  size=11, color=MUTED)], spacing=0) for p in coming]
              or [ft.Text("لا منشورات مجدولة", size=12, color=MUTED)]),
            ft.ElevatedButton("عرض الجدول", icon=ft.Icons.CALENDAR_MONTH, data="panel-schedule",
                              bgcolor=BLUE, color="#FFFFFF",
                              on_click=lambda e: go(TAB["content"]))]))

        ai_box = box(ft.Column([
            title("الذكاء الاصطناعي", ft.Icons.AUTO_AWESOME),
            *[ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE, color=GREEN, size=16), ft.Text(t, size=12)])
              for t in ("كتابة منشورات", "اقتراح وسوم", "تحليل أرقامك", "خطة للأسبوع القادم")],
            ft.ElevatedButton("ابدأ الآن", icon=ft.Icons.AUTO_FIX_HIGH, data="panel-ai-start",
                              bgcolor=PURPLE, color="#FFFFFF",
                              on_click=lambda e: open_assistant())]))

        def make(kind):
            state["ai"]["kind"] = kind
            open_ai("prompt")

        def tile(label, icon, colors, action, data):
            return ft.Container(
                ft.Column([ft.Icon(icon, color="#FFFFFF", size=26),
                           ft.Text(label, size=12, color="#FFFFFF")],
                          horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4),
                gradient=ft.LinearGradient(begin=ft.alignment.top_right,
                                           end=ft.alignment.bottom_left, colors=colors),
                border_radius=14, padding=14, alignment=ft.alignment.center, data=data,
                on_click=lambda e: action())

        content_box = box(ft.Column([
            title("إدارة المحتوى", ft.Icons.PLAY_CIRCLE),
            *pairs([
                tile("إنشاء فيديو", ft.Icons.MOVIE, ["#5B12B8", "#8B2CF5"],
                     lambda: make("فيديو"), "panel-tile-video"),
                tile("تصميم صورة", ft.Icons.IMAGE, ["#06348F", "#0A6CFF"],
                     lambda: make("صورة"), "panel-tile-image"),
                tile("جدولة النشر", ft.Icons.CALENDAR_MONTH, ["#06603F", "#10A86C"],
                     lambda: go(TAB["content"]), "panel-tile-schedule"),
                tile("نشر الآن", ft.Icons.SEND, ["#9A5200", "#E58A00"],
                     open_publish, "panel-tile-publish")])]))

        week = weekly_summary(accounts, stats, history)
        week_box = box(ft.Column([
            title("ملخص الأسبوع", ft.Icons.INSIGHTS),
            *([ft.Text(line, size=12) for line in list(week)[:4]]
              or [ft.Text("يظهر الملخص بعد تسجيل أرقام أسبوع", size=12, color=MUTED)])]))

        head = ft.Row([
            ft.Column([ft.Text("لوحة التحكم", size=22, weight=ft.FontWeight.BOLD),
                       ft.Text(f"آخر تحديث: {state['updated'] or '—'}", size=11, color=MUTED)],
                      spacing=0, expand=True),
            ft.IconButton(ft.Icons.REFRESH, on_click=refresh),
            ft.ElevatedButton("منشور جديد", icon=ft.Icons.ADD, data="panel-new", bgcolor=GREEN,
                              color="#04251A", on_click=lambda e: open_publish())])
        if not desktop:
            return [head, strip, *pairs(cards), chart_box, upcoming_box, ai_box, content_box,
                    week_box]
        return [
            head, strip,
            ft.Row([ft.Container(c, expand=1) for c in cards], spacing=10),
            ft.Row([ft.Container(chart_box, expand=3), ft.Container(upcoming_box, expand=2)],
                   spacing=10, vertical_alignment=ft.CrossAxisAlignment.START),
            ft.Row([ft.Container(ai_box, expand=1), ft.Container(content_box, expand=1),
                    ft.Container(week_box, expand=1)],
                   spacing=10, vertical_alignment=ft.CrossAxisAlignment.START),
        ]

    def games_tab():
        game_keys = [k for k in user_keys() if base(k) in GAME_KEYS]
        items = [ft.Row([title("الألعاب والبث", ft.Icons.SPORTS_ESPORTS),
                         ft.IconButton(ft.Icons.ADD, bgcolor=CARD, data="games-add",
                                       on_click=lambda e: go(TAB["index"]))],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN)]
        if not game_keys:
            items.append(box(ft.Column([
                ft.Text("لم تربط أي منصة ألعاب بعد (تويتش، كيك، ستيم، شطرنج...).", size=13),
                ft.ElevatedButton("ربط منصة ألعاب", icon=ft.Icons.LINK, data="games-link",
                                  bgcolor=BLUE, color="#FFFFFF",
                                  on_click=lambda e: go(TAB["index"]))])))
            return items
        count = total({k: stats.get(k, {}) for k in game_keys}, "followers")
        items.append(box(ft.Row([
            ft.Column([ft.Text("متابعو منصات الألعاب", size=12, color=MUTED),
                       ft.Text(f"{count:,}" if count is not None else "—", size=26,
                               weight=ft.FontWeight.BOLD)], spacing=0, expand=True),
            ft.Text(f"{len(game_keys)} حساب", color=MUTED)])))
        live_rows = []
        for key in game_keys:
            if base(key) != "twitch":
                continue
            data = stats.get(key) or {}
            live = bool(data.get("live"))
            live_rows.append(ft.Row([
                dot_badge(key, 26),
                ft.Text(account_name(key, accounts.get(key)), size=12, expand=True),
                ft.Text((f"مباشر · {data.get('views', 0):,} مشاهد" if live else "أوفلاين"),
                        size=11, color=GREEN if live else MUTED, data=f"live-{key}")]))
        items.append(box(ft.Column([
            title("البث المباشر", ft.Icons.SENSORS),
            *(live_rows or [ft.Text("مفيش قناة تويتش مربوطة — اربطها بـClient ID وSecret "
                                    "عشان تظهر حالة البث والمشاهدين هنا.", size=12, color=MUTED)])])))
        items += columns([detail_card(k) for k in game_keys])
        return items

    def ai_tab():
        def card(label, note, icon, action, data):
            return box(ft.Column([
                ft.Row([ft.Icon(icon, color=PURPLE), ft.Text(label, weight=ft.FontWeight.BOLD)]),
                ft.Text(note, size=12, color=MUTED),
                ft.ElevatedButton("فتح", data=data, bgcolor=PURPLE, color="#FFFFFF",
                                  on_click=lambda e: action())]))
        return [
            title("الذكاء الاصطناعي", ft.Icons.SMART_TOY),
            *columns([
                card("مساعدك الشخصي", "محادثة تعرف أرقامك وتقترح خطة ومنشورات",
                     ft.Icons.CHAT, open_assistant, "ai-tab-assistant"),
                card("أفكار منشورات", "أفكار جاهزة لكل منصة", ft.Icons.LIGHTBULB,
                     lambda: open_ai("ideas"), "ai-tab-ideas"),
                card("وصف ووسوم", "نص وهاشتاجات من فكرتك", ft.Icons.TAG,
                     lambda: open_ai("caption"), "ai-tab-caption"),
                card("برومبت صورة أو فيديو", "جاهز للصق في أدوات التوليد", ft.Icons.IMAGE,
                     lambda: open_ai("prompt"), "ai-tab-prompt"),
                card("تحليل أرقامي", "ملاحظات وخطوات للأسبوع القادم", ft.Icons.INSIGHTS,
                     lambda: open_ai("report"), "ai-tab-report"),
                card("قائمة الأدوات", f"أكثر من {len(TOOL_URL)} أداة مع وسم مجاني أو مدفوع",
                     ft.Icons.APPS, lambda: open_ai("tools"), "ai-tab-tools"),
            ]),
        ]

    def agents_screen():
        seg = state["agent_seg"]

        def pick(value):
            state["agent_seg"] = value
            render()

        tabs = ft.Row([
            ft.ElevatedButton("المساعدين", data="agent-tab-agents", expand=1,
                              bgcolor=BLUE if seg == "agents" else CARD, color="#FFFFFF",
                              on_click=lambda e: pick("agents")),
            ft.ElevatedButton("أدوات الذكاء", data="agent-tab-ai", expand=1,
                              bgcolor=BLUE if seg == "ai" else CARD, color="#FFFFFF",
                              on_click=lambda e: pick("ai"))], spacing=8)
        return [tabs, *(ai_tab() if seg == "ai" else agents_view())]

    def platforms_screen():
        seg = state["plat_seg"]

        def pick(value):
            state["plat_seg"] = value
            render()

        tabs = ft.Row([
            ft.ElevatedButton("ربط الحسابات", data="plat-link", expand=1,
                              bgcolor=BLUE if seg == "link" else CARD, color="#FFFFFF",
                              on_click=lambda e: pick("link")),
            ft.ElevatedButton("الألعاب والبث", data="plat-games", expand=1,
                              bgcolor=BLUE if seg == "games" else CARD, color="#FFFFFF",
                              on_click=lambda e: pick("games"))], spacing=8)
        return [tabs, *(games_tab() if seg == "games" else index())]

    if desktop:
        views = [home, agents_screen, content_tab, reports, index, games_tab,
                 lambda: plugins_view(False), ai_tab, browser_view, settings,
                 lambda: panel("library_view")(), lambda: panel("media_studio")()]
        TAB.update(agents=1, content=2, reports=3, index=4, games=5, plugins=6, ai=7,
                   browser=8, settings=9)
        BROWSER_TAB = 8
    else:
        views = [home, reports, index, content_tab, settings]
        BROWSER_TAB = -1


    def render():
        # الشات بياخد طول الصفحة كلها، فمفيش سكرول بره الصفحة وقت الشات
        body.scroll = None if state["view"] == "assistant" else ft.ScrollMode.AUTO
        if state["mode"] is None:
            body.controls = welcome()
        else:
            if state["view"] == "ai":
                body.controls = ai_view()
            elif state["view"] == "publish":
                body.controls = publish_view()
            elif state["view"] == "plugins":
                body.controls = plugins_view(True)
            elif state["view"] == "providers":
                body.controls = providers_view()
            elif state["view"] == "browser":
                body.controls = browser_view()
            elif state["view"] == "calendar":
                body.controls = calendar_view()
            elif state["view"] == "inbox":
                body.controls = inbox_view()
            elif state["view"] == "stats":
                body.controls = stats_view()
            elif state["view"] == "media":
                body.controls = media_view()
            elif state["view"] == "agents":
                body.controls = agents_view()
            elif state["view"] == "assistant":
                body.controls = assistant_view()
            elif state["view"] == "income":
                body.controls = income_view()
            else:
                body.controls = detail() if state["detail"] else views[state["tab"]]()
        if state["busy"]:
            body.controls.insert(0, ft.ProgressBar(color=CYAN))
        nav.visible = state["mode"] is not None and state["view"] != "browser"
        page.update()

    def go(tab):
        state["tab"] = tab
        state["detail"] = None
        state["view"] = "browser" if tab == BROWSER_TAB else None
        if desktop:
            nav.select(tab)
        else:
            nav.selected_index = tab
        render()

    def show(key):
        state["detail"] = key
        render()

    if desktop:
        # قائمة جانبية بعناوين أقسام + زر طيّ
        GROUPS = [
            (None, [(0, ft.Icons.HOME_OUTLINED, "الرئيسية"),
                    (1, ft.Icons.SUPPORT_AGENT, "المساعدين")]),
            ("المحتوى والتقارير", [(2, ft.Icons.EDIT_NOTE, "المحتوى"),
                                   (3, ft.Icons.BAR_CHART, "التقارير")]),
            ("المنصات", [(4, ft.Icons.EXPLORE, "الفهرس"),
                         (5, ft.Icons.SPORTS_ESPORTS, "الألعاب والبث")]),
            ("الأدوات", [(11, ft.Icons.AUTO_AWESOME, "استوديو التوليد"),
                         (10, ft.Icons.STOREFRONT, "مكتبة البلجنات"),
                         (6, ft.Icons.EXTENSION, "بلجنات النشر"),
                         (7, ft.Icons.SMART_TOY, "الذكاء"),
                         (8, ft.Icons.PUBLIC, "المتصفح")]),
            (None, [(9, ft.Icons.SETTINGS, "الإعدادات")]),
        ]
        nav_rows, compact_hidden = [], []
        column = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO, expand=True)

        def nav_row(index, icon, label):
            ic = ft.Icon(icon, size=18, color="#9AA6B5")
            tx = ft.Text(label, size=13, color="#C9D1DC", max_lines=1,
                         overflow=ft.TextOverflow.ELLIPSIS)
            cont = ft.Container(
                ft.Row([ic, tx], spacing=10,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.padding.symmetric(horizontal=10, vertical=9),
                border_radius=10, bgcolor=ft.Colors.TRANSPARENT, data=f"nav-{index}",
                on_click=lambda e, i=index: go(i))
            nav_rows.append((index, cont, ic, tx))
            return cont

        for head, items in GROUPS:
            if head:
                hid = ft.Container(
                    ft.Text(head, size=10, color=MUTED, weight=ft.FontWeight.BOLD),
                    padding=ft.padding.only(left=12, top=12, bottom=4),
                    data=f"nav-head-{head}", visible=not state["nav_collapsed"])
                compact_hidden.append(hid)
                column.controls.append(hid)
            elif column.controls:
                hid = ft.Container(
                    ft.Divider(height=1, color=LINE),
                    padding=ft.padding.symmetric(vertical=6),
                    visible=not state["nav_collapsed"])
                compact_hidden.append(hid)
                column.controls.append(hid)
            column.controls += [nav_row(i, icon, text) for i, icon, text in items]

        brand_box = ft.Container(
            ft.Text("عداد المنصات", size=13, weight=ft.FontWeight.BOLD),
            expand=True, visible=not state["nav_collapsed"])
        toggle = ft.IconButton(
            icon=ft.Icons.CHEVRON_LEFT if not state["nav_collapsed"] else ft.Icons.CHEVRON_RIGHT,
            icon_size=18, data="nav-collapse",
            on_click=lambda e: toggle_nav())
        pub = ft.FilledButton("منشور جديد", icon=ft.Icons.SEND, data="rail-publish",
                              bgcolor=BLUE, color="#FFFFFF",
                              on_click=lambda e: open_publish(),
                              visible=not state["nav_collapsed"])
        pub_icon = ft.IconButton(icon=ft.Icons.SEND, data="rail-publish-icon",
                                 bgcolor=BLUE,
                                 icon_color="#FFFFFF", visible=state["nav_collapsed"],
                                 on_click=lambda e: open_publish())
        side = ft.Container(
            ft.Column([ft.Row([ft.Icon(ft.Icons.AUTO_AWESOME, color=CYAN, size=18),
                               brand_box, toggle], spacing=6,
                              vertical_alignment=ft.CrossAxisAlignment.CENTER),
                       ft.Container(column, expand=True),
                       ft.Column([pub, pub_icon], spacing=0, tight=True)],
                      spacing=10, expand=True),
            width=72 if state["nav_collapsed"] else 216, bgcolor=CARD, data="side-nav",
            padding=ft.padding.symmetric(horizontal=6, vertical=10))

        def paint():
            narrow = state["nav_collapsed"]
            for index, cont, ic, tx in nav_rows:
                on = index == state["tab"]
                cont.bgcolor = BLUE if on else ft.Colors.TRANSPARENT
                ic.color = "#FFFFFF" if on else "#9AA6B5"
                tx.color = "#FFFFFF" if on else "#C9D1DC"
                tx.weight = ft.FontWeight.BOLD if on else ft.FontWeight.NORMAL
                tx.visible = not narrow
                cont.content.alignment = (ft.MainAxisAlignment.CENTER if narrow
                                          else ft.MainAxisAlignment.START)

        def toggle_nav():
            state["nav_collapsed"] = not state["nav_collapsed"]
            narrow = state["nav_collapsed"]
            side.width = 72 if narrow else 216
            toggle.icon = ft.Icons.CHEVRON_RIGHT if narrow else ft.Icons.CHEVRON_LEFT
            brand_box.visible = not narrow
            pub.visible = not narrow
            pub_icon.visible = narrow
            for control in compact_hidden:
                control.visible = not narrow
            paint()
            page.update()

        class SideNav:
            def __init__(self, control):
                self.control = control

            @property
            def visible(self):
                return self.control.visible

            @visible.setter
            def visible(self, value):
                self.control.visible = value

            @property
            def selected_index(self):
                return state["tab"]

            @selected_index.setter
            def selected_index(self, value):
                go(value)

            def select(self, value):
                state["tab"] = value
                paint()

            def on_change(self, e=None):
                pass

        nav = SideNav(side)
        side.nav = nav
        paint()
        page.add(ft.SafeArea(ft.Row([
            side, ft.VerticalDivider(width=1, color=LINE),
            ft.Container(body, padding=12, expand=True)], expand=True,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH), expand=True))
    else:
        nav = ft.NavigationBar(
            bgcolor=CARD, indicator_color=BLUE,
            on_change=lambda e: go(e.control.selected_index),
            destinations=[ft.NavigationBarDestination(icon=icon, label=label)
                          for icon, label in [(ft.Icons.HOME, "الرئيسية"),
                                              (ft.Icons.BAR_CHART, "التقارير"),
                                              (ft.Icons.EXPLORE, "الفهرس"),
                                              (ft.Icons.EDIT_NOTE, "المحتوى"),
                                              (ft.Icons.SETTINGS, "الإعدادات")]])
        page.navigation_bar = nav
        page.add(ft.SafeArea(ft.Container(body, padding=12, expand=True), expand=True))
    nav.visible = state["mode"] is not None
    if not SHARED_OPTION:
        seed_adham(); drop_shared()
    render()
    if state["mode"]:
        refresh()
    browser_window.log("startup")  # تقرير الفحص في %APPDATA%\\SocialCounter\\browser.log
    check_update(False)


if __name__ == "__main__":
    ft.app(main, assets_dir="assets")

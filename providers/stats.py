"""محرّك قراءة أرقام المنصات (منقول من التطبيق القديم بدون أي اعتماد على Flet).

كل دالة بتاخد بيانات الحساب (توكن/رابط/اسم) وبترجّع قاموس أرقام، أو بترفع ValueError
برسالة عربية مفهومة. الشبكة عن طريق httpx.
"""
import json
import re

import httpx

from .base import ProviderError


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

FIELDS = {
    "youtube": [("channel", "رابط القناة أو @الاسم"), ("key", "مفتاح API (اختياري)")],
    "telegram": [("chat", "رابط القناة العامة أو @الاسم")],
    "facebook": [("page", "اسم الصفحة أو رابطها"), ("token", "رمز وصول الصفحة (اختياري)"),
                  ("manual", "رقم المتابعين يدوي (اختياري)")],
    "instagram": [("token", "رمز وصول Instagram (حساب أعمال أو صانع محتوى)")],
}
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

# منصات بتقرأ من الصفحة العامة لو مفيش توكن، فالحقل ده بيغني عن السر.
PUBLIC_OK = {"facebook": "page"}
RELIABLE = set(FIELDS)  # منصات لها قراءة مخصصة، والباقي قراءة عامة تجريبية
AUTO = set(FIELDS)

METRICS = [
]

def get_json(url, params):
    try:
        response = httpx.get(url, params=params, timeout=20)
    except ProviderError:
        raise
    except UnicodeError:
        raise ValueError("المفتاح أو النص فيه حروف غير مدعومة — انسخ المفتاح الإنجليزي "
                         "من موقع المزوّد لوحده")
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
    except ProviderError:
        raise
    except UnicodeError:
        raise ValueError("المفتاح أو النص فيه حروف غير مدعومة — انسخ المفتاح الإنجليزي "
                         "من موقع المزوّد لوحده")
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
    name = last_part(c["chat"]).lstrip("@")
    try:
        response = httpx.get(f"https://t.me/{name}", timeout=20,
                             headers={"Accept-Language": "en"})
    except ProviderError:
        raise
    except UnicodeError:
        raise ValueError("المفتاح أو النص فيه حروف غير مدعومة — انسخ المفتاح الإنجليزي "
                         "من موقع المزوّد لوحده")
    except httpx.HTTPError:
        raise ValueError("تعذر الاتصال بالإنترنت")
    return {"followers": parse_telegram(response.text)}

def fetch_facebook(c):
    """فيسبوك: بتوكن صفحة (أرقام + تعليقات)، أو من الصفحة العامة، أو رقم يدوي."""
    if not (c.get("token") or "").strip():
        try:
            return fetch_facebook_public(c)
        except ValueError:
            manual = (c.get("manual") or "").replace(",", "").strip()
            if manual.isdecimal():
                return {"followers": int(manual),
                        "handle": last_part(c.get("page") or "")}
            raise
    result = get_json("https://graph.facebook.com/me",
                      {"fields": "followers_count,fan_count", "access_token": c["token"]})
    if "followers_count" not in result:
        raise ValueError("استخدم رمز وصول صفحة وليس حساباً شخصياً")
    data = {"followers": int(result["followers_count"])}
    if result.get("fan_count") is not None:
        data["likes"] = int(result["fan_count"])
    try:  # تعليقات آخر 50 منشور
        posts = get_json("https://graph.facebook.com/me/posts",
                         {"fields": "comments.summary(true).limit(0)", "limit": 50,
                          "access_token": c["token"]})
        data["comments"] = sum(int((post.get("comments") or {}).get("summary", {})
                                   .get("total_count", 0)) for post in posts.get("data", []))
    except (ValueError, KeyError, TypeError):
        pass
    return data

def fetch_instagram(c):
    if not c.get("token"):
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

# فيسبوك بيقفل الصفحة على المتصفح العادي، لكن بيرد على وكيل المعاينة بتاعه
# بصفحة كاملة فيها عدد المتابعين — ده مسار القراءة العام (من غير توكن).
FB_PREVIEW = {"User-Agent": "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
              "Accept-Language": "en-US,en;q=0.9"}

def fetch_facebook_public(c):
    handle = last_part(c.get("page") or c.get("user") or c.get("handle") or "").lstrip("@")
    if not handle:
        raise ValueError("اكتب اسم الصفحة أو رابطها")
    try:
        response = httpx.get(f"https://www.facebook.com/{handle}", headers=FB_PREVIEW,
                             timeout=25, follow_redirects=True)
    except ProviderError:
        raise
    except httpx.HTTPError:
        raise ValueError("تعذر الاتصال بالإنترنت")
    if response.status_code != 200:
        raise ValueError("فيسبوك رفض قراءة الصفحة من غير تسجيل دخول. حط رمز وصول الصفحة، "
                         "أو اكتب رقم المتابعين في خانة الرقم اليدوي")
    html = response.text
    data = {"handle": handle}
    followers = re.search(r"([\d.,]+[KMB]?)\s*(?:followers|متابع)", html, re.I)
    if followers:
        data["followers"] = number(followers.group(1))
    likes = re.search(r"([\d.,]+[KMB]?)\s*(?:likes|إعجاب)", html, re.I)
    if likes:
        data["likes"] = number(likes.group(1))
    if "followers" not in data:
        raise ValueError("فيسبوك مش بيرجّع الرقم للزوار. حط رمز وصول الصفحة، "
                         "أو اكتب رقم المتابعين في خانة الرقم اليدوي")
    return data
def get_json_h(url, params, headers):
    """GET مع هيدرز (توكن/Client-Id) ورسائل خطأ عربية."""
    try:
        response = httpx.get(url, params=params, headers=headers, timeout=20)
    except ProviderError:
        raise
    except UnicodeError:
        raise ValueError("المفتاح أو النص فيه حروف غير مدعومة — انسخ المفتاح الإنجليزي "
                         "من موقع المزوّد لوحده")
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
    except ProviderError:
        raise
    except UnicodeError:
        raise ValueError("المفتاح أو النص فيه حروف غير مدعومة — انسخ المفتاح الإنجليزي "
                         "من موقع المزوّد لوحده")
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

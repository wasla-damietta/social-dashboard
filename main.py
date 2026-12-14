import random
from datetime import datetime

import flet as ft

# الاسم: (اللون، الأيقونة) مجمّعة حسب الفئة
GROUPS = {
    "تواصل": "Instagram:#E1306C:📷,Twitter/X:#1DA1F2:🐦,Facebook:#1877F2:📘,TikTok:#FE2C55:🎵,Snapchat:#FFFC00:👻,LinkedIn:#0A66C2:💼,Pinterest:#E60023:📌,Reddit:#FF4500:🤖,Threads:#9E9E9E:🧵,WhatsApp:#25D366:💬,Telegram:#26A5E4:✈️,Discord:#5865F2:🎮,WeChat:#07C160:🟢,Line:#00C300:💚,Viber:#7360F2:📞,Signal:#3A76F0:🔒",
    "فيديو": "YouTube:#FF0000:▶️,Twitch:#9146FF:🎥,Vimeo:#1AB7EA:🎬,Dailymotion:#0066DC:📺,Kick:#53FC18:⚡,Rumble:#85C742:🟩",
    "ألعاب": "Steam:#66C0F4:🎮,Epic Games:#BBBBBB:🕹️,PlayStation:#2E6DF6:🎯,Xbox:#107C10:🟢,Nintendo:#E60012:🍄,Roblox:#E2231A:🧱,Fortnite:#7B7BFF:🏆,Minecraft:#62B47A:⛏️,PUBG:#F2A900:🔫,Call of Duty:#9E9E9E:🎖️,Valorant:#FF4655:🎯,League of Legends:#C28F2C:⚔️,Genshin Impact:#4A90E2:✨,EA Sports:#FF4747:⚽,Ubisoft:#0070FF:🗡️,Riot Games:#D13639:🔥,Mobile Legends:#0066FF:🛡️,Free Fire:#FF6B00:💥",
    "محتوى": "Flickr:#0063DC:🖼️,DeviantArt:#05CC47:🎨,Behance:#1769FF:🎭,Dribbble:#EA4C89:🏀,Medium:#9E9E9E:✍️,Substack:#FF6719:📰,SoundCloud:#FF5500:🎧,Spotify:#1DB954:🎵,Apple Music:#FA243C:🍎",
    "تجارة": "Etsy:#F16521:🛍️,eBay:#E53238:🏷️,Amazon:#FF9900:📦,Shopify:#7AB55C:🛒,Upwork:#6FDA44:💼,Fiverr:#1DBF73:🎯,GitHub:#9E9E9E:🐙,GitLab:#FC6D26:🦊,Stack Overflow:#F58025:📚,Quora:#B92B27:❓",
    "أخرى": "Clubhouse:#F0E5D8:🎙️,Mastodon:#6364FF:🐘,Bluesky:#1185FE:🦋,Tumblr:#7A8AA8:📝,VK:#0077FF:🇷🇺,Weibo:#E6162D:🇨🇳,Douyin:#9E9E9E:🎶,Likee:#FF0066:🌟,Bigo Live:#00C4FF:📡,Periscope:#40A4C4:🔭",
}

PLATFORMS = {}
for category, items in GROUPS.items():
    for item in items.split(","):
        name, color, icon = item.split(":")
        PLATFORMS[name] = {"color": color, "icon": icon, "category": category}


def fetch_stats():
    """بيانات تجريبية عشوائية (ليست حقيقية)."""
    return {
        "followers": random.randint(500, 500000),
        "posts": random.randint(10, 5000),
        "engagement": round(random.uniform(1.0, 12.0), 2),
        "growth": round(random.uniform(-8, 30), 1),
    }


def main(page: ft.Page):
    page.title = "لوحة التواصل والألعاب"
    page.theme_mode = ft.ThemeMode.DARK
    page.rtl = True
    page.padding = 10

    stats = {}
    state = {"category": "الكل", "query": ""}

    summary = ft.Text(size=13)
    updated = ft.Text(size=11, color="#888899")
    grid = ft.GridView(expand=True, max_extent=220, child_aspect_ratio=0.95,
                       spacing=8, run_spacing=8)
    chips = ft.Row(scroll=ft.ScrollMode.AUTO)

    def card(name):
        info, data = PLATFORMS[name], stats[name]
        up = data["growth"] >= 0
        return ft.Container(
            bgcolor="#1E1E2E",
            border_radius=16,
            padding=12,
            content=ft.Column(spacing=3, controls=[
                ft.Text(f"{info['icon']} {name}", weight=ft.FontWeight.BOLD,
                        max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Text(f"{data['followers']:,}", size=22,
                        weight=ft.FontWeight.BOLD, color=info["color"]),
                ft.Text("متابع", size=11, color="#888899"),
                ft.Text(f"📝 {data['posts']:,}", size=12),
                ft.Text(f"💬 {data['engagement']}%", size=12),
                ft.Text(f"{'▲' if up else '▼'} {abs(data['growth'])}%", size=12,
                        color="#00D26A" if up else "#FF4757"),
            ]),
        )

    def render():
        visible = [
            n for n, p in PLATFORMS.items()
            if state["category"] in ("الكل", p["category"])
            and state["query"] in n.lower()
        ]
        grid.controls = [card(n) for n in visible]

        if visible:
            followers = sum(stats[n]["followers"] for n in visible)
            engagement = sum(stats[n]["engagement"] for n in visible) / len(visible)
            top = max(visible, key=lambda n: stats[n]["followers"])
            summary.value = (f"👥 {followers:,}   💬 {engagement:.2f}%   "
                             f"🌐 {len(visible)}\n🏆 {top}")
        else:
            summary.value = "لا توجد نتائج"

        chips.controls = [
            ft.ElevatedButton(
                c,
                bgcolor="#7C3AED" if c == state["category"] else "#2A2A3E",
                color="#FFFFFF",
                on_click=lambda e, c=c: select(c),
            )
            for c in ["الكل", *GROUPS]
        ]
        page.update()

    def select(category):
        state["category"] = category
        render()

    def search(e):
        state["query"] = e.control.value.lower().strip()
        render()

    def refresh(e=None):
        for name in PLATFORMS:
            stats[name] = fetch_stats()
        updated.value = f"آخر تحديث {datetime.now():%H:%M:%S} (بيانات تجريبية)"
        render()

    page.add(
        ft.SafeArea(
            expand=True,
            content=ft.Column(expand=True, controls=[
                ft.Row([
                    ft.TextField(hint_text="🔍 بحث عن منصة...", expand=True,
                                 on_change=search),
                    ft.IconButton(ft.Icons.REFRESH, on_click=refresh),
                ]),
                chips,
                summary,
                updated,
                grid,
            ]),
        )
    )
    refresh()


ft.app(main)

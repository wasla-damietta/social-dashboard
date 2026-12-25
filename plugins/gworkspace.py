"""Google Workspace: قراءة بس (ملفات درايف + أحداث التقويم) — مفيش أي كتابة."""
from .base import Plugin, PublishError, get_json

DRIVE = "https://www.googleapis.com/drive/v3/files"
CALENDAR = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


class GoogleWorkspace(Plugin):
    key, name = "gworkspace", "Google Workspace (قراءة)"
    icon, auth, kind, state = "◆", "oauth", "read", "ready"
    fields = [("token", "توكن وصول Google (OAuth، قراءة فقط)", True)]
    help = ("توكن OAuth بصلاحية قراءة (drive.readonly أو calendar.readonly). "
            "البلجن بيقرا آخر الملفات والأحداث — مش بيكتب ولا بيرفع حاجة.")

    def publish(self, creds, text, media=""):
        raise PublishError("Google Workspace بلجن قراءة — مفيش نشر منه")

    def read(self, creds):
        token = str((creds or {}).get("token") or "").strip()
        if not token:
            raise PublishError("محتاج توكن وصول Google")
        headers = {"authorization": "Bearer " + token}
        files = get_json(DRIVE, {"pageSize": 5, "orderBy": "modifiedTime desc",
                                 "fields": "files(name,modifiedTime,mimeType)",
                                 "access_token": token})
        events = get_json(CALENDAR, {"maxResults": 5, "singleEvents": "true",
                                     "orderBy": "startTime", "access_token": token})
        return {"ok": True,
                "files": [{"name": f.get("name") or "", "modified": f.get("modifiedTime") or ""}
                          for f in (files.get("files") or [])],
                "events": [{"title": e.get("summary") or "",
                            "start": ((e.get("start") or {}).get("dateTime")
                                      or (e.get("start") or {}).get("date") or "")}
                           for e in (events.get("items") or [])]}

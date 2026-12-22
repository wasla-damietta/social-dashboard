"""قراءة الصفحة والتصرف فيها.

طريقتان: من WebView داخل التطبيق عبر JavaScript (ويندوز/WebView2)، أو من الشبكة
لصفحة عامة (أي نظام) — نفس الشكل في الحالتين.
"""
import json
import re

import httpx

MARK_PAGE = "WASLA_PAGE:"
MARK_ACT = "WASLA_ACT:"
LIMIT = 8000


class PageError(ValueError):
    pass


def read_script(limit=LIMIT):
    """سكربت يقرأ الصفحة ويطبعها في الكونسول بعلامة يعرفها التطبيق."""
    return """(function(){try{
var t=(document.body&&document.body.innerText||'').slice(0,%d);
var l=Array.from(document.querySelectorAll('a[href]')).slice(0,30).map(function(a){
  return ((a.innerText||'').trim().slice(0,60)+' -> '+a.href);});
var f=Array.from(document.querySelectorAll('input,textarea')).slice(0,12).map(function(e,i){
  return e.tagName+' '+(e.getAttribute('placeholder')||e.name||e.id||e.type||'')+' #'+i;});
console.log('%s'+JSON.stringify({title:document.title,url:location.href,text:t,links:l,fields:f}));
}catch(e){console.log('%s'+JSON.stringify({error:String(e)}));}})()""" % (limit, MARK_PAGE, MARK_PAGE)


def read_expr(limit=LIMIT):
    """تعبير JS يرجّع بيانات الصفحة مباشرة (لـpywebview evaluate_js)."""
    return """(function(){try{
var t=(document.body&&document.body.innerText||'').slice(0,%d);
var l=Array.from(document.querySelectorAll('a[href]')).slice(0,30).map(function(a){
  return ((a.innerText||'').trim().slice(0,60)+' -> '+a.href);});
var f=Array.from(document.querySelectorAll('input,textarea')).slice(0,12).map(function(e,i){
  return e.tagName+' '+(e.getAttribute('placeholder')||e.name||e.id||e.type||'')+' #'+i;});
return {title:document.title,url:location.href,text:t,links:l,fields:f};
}catch(e){return {error:String(e)};}})()""" % limit


def fill_script(index, value):
    """يملأ الحقل رقم index ويطلق حدث input حتى يقبله الموقع."""
    return """(function(){var el=document.querySelectorAll('input,textarea')[%d];
if(!el){console.log('%smissing');return 'missing';}
el.focus(); el.value=%s;
el.dispatchEvent(new Event('input',{bubbles:true}));
el.dispatchEvent(new Event('change',{bubbles:true}));
console.log('%sfilled');return 'filled';})()""" % (index, MARK_ACT, json.dumps(value, ensure_ascii=False), MARK_ACT)


def click_script(text):
    """يضغط أول زر أو رابط نصه يطابق النص المطلوب."""
    return """(function(){var want=%s;
var all=Array.from(document.querySelectorAll('button,a,[role=button]'));
var hit=all.find(function(e){return ((e.innerText||'').trim().indexOf(want)>=0);});
if(!hit){console.log('%smissing');return 'missing';}
hit.click(); console.log('%sclicked');return 'clicked';})()""" % (
        json.dumps(text, ensure_ascii=False), MARK_ACT, MARK_ACT)


def parse(message):
    """يحوّل رسالة كونسول إلى (نوع، بيانات)."""
    message = message or ""
    for mark, kind in ((MARK_PAGE, "page"), (MARK_ACT, "act")):
        if mark in message:
            payload = message.split(mark, 1)[1]
            try:
                return kind, json.loads(payload)
            except ValueError:
                return kind, {"raw": payload[:500]}
    return "", {}


TAGS = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.S | re.I)
TAG = re.compile(r"<[^>]+>")
SPACES = re.compile(r"[ \t\r\f\v]+")
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)


def text_of(html, limit=LIMIT):
    """نص الصفحة من HTML خام، بلا وسوم ولا سكربتات."""
    body = TAGS.sub(" ", html or "")
    body = TAG.sub(" ", body)
    body = SPACES.sub(" ", body)
    body = re.sub(r"\n\s*\n+", "\n", body)
    return body.strip()[:limit]


def fetch_page(url, limit=LIMIT):
    """قراءة صفحة عامة من الشبكة — البديل حين لا يعمل WebView."""
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise PageError("الرابط يجب أن يبدأ بـhttp:// أو https://")
    try:
        response = httpx.get(url, timeout=30, follow_redirects=True,
                             headers={"user-agent": "Mozilla/5.0 (Social Counter)"})
    except httpx.HTTPError:
        raise PageError("تعذر الوصول إلى الصفحة")
    if response.status_code >= 400:
        raise PageError(f"رفض الموقع الطلب ({response.status_code})")
    title = TITLE.search(response.text or "")
    return {"title": (title.group(1).strip()[:120] if title else url),
            "url": str(response.url),
            "text": text_of(response.text, limit),
            "links": [],
            "fields": []}


def page_prompt(page, question=""):
    """نص السؤال المرسل للمزوّد: محتوى الصفحة + المطلوب."""
    text = (page or {}).get("text", "")
    head = f"عنوان الصفحة: {(page or {}).get('title', '')}\nالرابط: {(page or {}).get('url', '')}\n\n"
    body = text[:6000]
    return head + body + "\n\n" + (question or "لخّص الصفحة في خمس نقاط عملية بالعربية.")

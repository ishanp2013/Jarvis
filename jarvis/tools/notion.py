"""Notion through its official API with your own internal integration token (Connections -> Notion).

Notion only shows an integration the pages you share with it (page menu -> Connections -> add your
integration), so Jarvis can't see anything else in your workspace. Token kept in Credential Manager."""
import re

import httpx

from . import net
from ..config import get_secret, settings

API = "https://api.notion.com/v1"


def connected():
    return bool(settings.get("notion_enabled") and get_secret("notion_token"))


def _req(method, path, **kw):
    token = get_secret("notion_token")
    if not token:
        raise RuntimeError("Notion isn't connected. Add an integration token under Connections.")
    with net.reach("Notion"):
        r = httpx.request(method, API + path, timeout=20, headers={
            "Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28", "Content-Type": "application/json"}, **kw)
    if r.status_code >= 400:
        msg = net.body(r, "Notion").get("message", "")
        if r.status_code == 401:
            raise RuntimeError("Notion doesn't accept your token any more. Paste a new one under Connections, Notion.")
        if r.status_code == 429:
            raise RuntimeError("Notion is asking me to slow down. Try again in a minute.")
        raise RuntimeError(f"Notion error {r.status_code}: {msg}")
    return net.body(r, "Notion")


def whoami():
    me = _req("GET", "/users/me")
    return me.get("name") or me.get("bot", {}).get("workspace_name") or "Notion integration"


def _title(obj):
    props = obj.get("properties", {})
    for p in props.values():
        if p.get("type") == "title" and p.get("title"):
            return "".join(t.get("plain_text", "") for t in p["title"])
    if obj.get("title"):  # databases
        return "".join(t.get("plain_text", "") for t in obj["title"])
    return "Untitled"


def search(query="", limit=10):
    res = _req("POST", "/search", json={"query": query, "page_size": limit,
                                         "sort": {"direction": "descending", "timestamp": "last_edited_time"}})
    return [{"id": o["id"], "type": o["object"], "title": _title(o), "url": o.get("url", ""),
             "edited": o.get("last_edited_time", "")[:10]} for o in res.get("results", [])]


def _text(block):
    b = block.get(block.get("type"), {})
    txt = "".join(t.get("plain_text", "") for t in b.get("rich_text", []))
    kind = block.get("type")
    if kind == "to_do":
        return ("[x] " if b.get("checked") else "[ ] ") + txt
    if kind in ("bulleted_list_item", "numbered_list_item"):
        return "- " + txt
    if kind and kind.startswith("heading"):
        return "## " + txt
    return txt


def read_page(page_id, max_chars=6000):
    page = _req("GET", f"/pages/{page_id}")
    body, more = "", {}
    while len(body) < max_chars:
        res = _req("GET", f"/blocks/{page_id}/children", params={"page_size": 100, **more})
        body += "".join(t + "\n" for t in (_text(b) for b in res.get("results", [])) if t)
        if not res.get("has_more"):
            break
        more = {"start_cursor": res["next_cursor"]}
    body = body.strip()
    return {"title": _title(page), "url": page.get("url", ""), "text": body[:max_chars]}


def _para(text):
    return {"object": "block", "type": "paragraph",
            "paragraph": {"rich_text": [{"type": "text", "text": {"content": text}}]}}


def _paras(text):
    """The text as paragraphs of at most 1,900 characters (Notion's limit is 2,000), split between words, nothing left out."""
    out = []
    for p in text.split("\n\n"):
        while len(p) > 1900:
            cut = p.rfind(" ", 1000, 1900)
            cut = cut if cut > 0 else 1900
            out.append(p[:cut])
            p = p[cut:].lstrip()
        if p.strip():
            out.append(p)
    return [_para(p) for p in out]


def _append(block, paras):
    for i in range(0, len(paras), 100):      # Notion takes 100 at a time
        _req("PATCH", f"/blocks/{block}/children", json={"children": paras[i:i + 100]})


def add_note(text, title=""):
    """Appends to the page named in Settings (or the most recently edited shared page). With a title,
    creates a new sub-page there instead."""
    parent = settings.get("notion_page_id", "").strip()
    if found := re.search(r"[0-9a-f]{32}|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", parent.lower()):
        parent = found.group(0)  # accepts a pasted page link as well as a bare ID
    if not parent:
        pages = [p for p in search("", 20) if p["type"] == "page"]
        if not pages:
            raise RuntimeError("Share at least one Notion page with your Jarvis integration first.")
        parent = pages[0]["id"]
    paras = _paras(text)
    if title:
        page = _req("POST", "/pages", json={"parent": {"page_id": parent},
                                            "properties": {"title": {"title": [{"text": {"content": title[:200]}}]}},
                                            "children": paras[:100]})
        _append(page.get("id"), paras[100:])
        return f"Created the Notion page \"{title}\"."
    _append(parent, paras)
    return "Added that to Notion."

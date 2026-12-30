"""Free web research: web search (several engines, no key) plus readable page extraction."""
import ipaddress
import re
import socket
import threading
import time
from urllib.parse import unquote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from ddgs import DDGS
from ddgs.exceptions import DDGSException

# Wikipedia asks programs to name themselves with a contact link; generic library names get refused.
UA = {"User-Agent": "JarvisAssistant/1.0 (personal study assistant; https://github.com/ishanp2013/Jarvis)",
      "Accept-Language": "en-GB,en;q=0.8"}


def _in_time(work, seconds=20):
    """work()'s result, or an error after `seconds`: a search engine that never answers mustn't freeze Jarvis."""
    out = {}

    def run():
        try:
            out["result"] = work()
        except Exception as e:
            out["error"] = e

    t = threading.Thread(target=run, daemon=True, name="web-search")
    t.start()
    t.join(seconds)
    if "result" in out:
        return out["result"]
    raise out.get("error") or TimeoutError("The web search took too long.")


_FILLER = set("a an the of for to in on at is are was were be do does did what whats which who how why when where can could would should i me my you "
              "your please find search look up tell about and or with from there any some best latest".split())
BLOCKED = "Web search is blocked right now: the search sites aren't giving me any results. Try again in a few minutes."


def _shorter(query):
    """The words that matter, at most six: a long question often finds nothing."""
    words = re.sub(r"[^\w\s.+#-]", " ", query.replace("'", "")).split()
    return " ".join([w for w in words if w.lower() not in _FILLER][:6]) or query


def _tries(query):
    """What to ask, in order: every engine, then shorter words, then only the engines that block least, after a pause."""
    yield query, "auto", 0
    if (short := _shorter(query)).lower() != query.lower().strip():
        yield short, "auto", 0
    yield short, "duckduckgo,yahoo,mojeek,startpage", 1.5


def _ask(kind, query, max_results, seconds=25, **kw):
    end, err = time.time() + seconds, None
    for words, engines, pause in _tries(query):
        time.sleep(pause)
        left = end - time.time()
        if left < 2:
            break
        backend = "duckduckgo,bing,yahoo" if kind == "news" and engines != "auto" else engines

        def work():
            with DDGS() as d:
                return list(getattr(d, kind)(words, max_results=max_results, backend=backend, **kw))

        try:
            if rows := _in_time(work, min(20, left)):
                return rows
        except (DDGSException, TimeoutError) as e:
            err = e
    if err and re.search(r"connect|dns|resolve", str(err), re.I):
        raise RuntimeError("I couldn't reach the search sites. Check your internet connection and try again.") from err
    raise RuntimeError(BLOCKED) from err


def search(query, max_results=5):
    return [{"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")}
            for r in _ask("text", query, max_results, safesearch="moderate")]


def news(query, max_results=5):
    return [{"title": r.get("title", ""), "url": r.get("url", ""), "date": r.get("date", ""),
             "source": r.get("source", ""), "snippet": r.get("body", "")} for r in _ask("news", query, max_results)]


def _public_host(url):
    """True when every address behind this link is on the public internet (not this laptop, the home network or a private VPN)."""
    try:
        found = {ipaddress.ip_address(a[4][0].split("%")[0]) for a in socket.getaddrinfo(urlparse(url).hostname or "", None)}
    except (OSError, ValueError):
        return False
    found = {getattr(ip, "ipv4_mapped", None) or ip for ip in found}
    return bool(found) and all(ip.is_global and not ip.is_multicast for ip in found)


def _get(url):
    """The page, following redirects one at a time so that none of them can lead to a private address."""
    for _ in range(8):
        if urlparse(url).scheme not in ("http", "https") or not _public_host(url):
            raise RuntimeError("Only public http(s) pages can be fetched.")
        r = httpx.get(url, headers=UA, timeout=12, follow_redirects=False)
        if not r.has_redirect_location:
            r.raise_for_status()
            return r
        url = urljoin(url, r.headers["location"])
    raise RuntimeError("Could not load the page: it keeps redirecting.")


def _why(e):
    if isinstance(e, httpx.HTTPStatusError):
        return f"the site answered with error {e.response.status_code}"
    return "it took too long" if isinstance(e, httpx.TimeoutException) else "the site couldn't be reached"


def _wikipedia(url, lang, title, max_chars):
    """Wikipedia asks programs to use its API rather than scrape article pages."""
    try:
        r = httpx.get(f"https://{lang}.wikipedia.org/w/api.php", headers=UA, timeout=12, params={
            "action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "format": "json",
            "titles": unquote(title).replace("_", " ")})
        r.raise_for_status()
        page = next(iter(r.json()["query"]["pages"].values()))
    except httpx.HTTPError as e:
        return {"url": url, "error": f"Could not load the article: {_why(e)}."}
    except (KeyError, ValueError):
        return {"url": url, "error": "Could not load the article: Wikipedia sent something I couldn't read."}
    if "missing" in page or not page.get("extract"):
        return {"url": url, "error": f"Wikipedia ({lang}) has no article called \"{page.get('title', title)}\"."}
    return {"url": url, "title": page.get("title", title) + " - Wikipedia", "text": page.get("extract", "")[:max_chars]}


def fetch_page(url, max_chars=6000):
    """Main text of a public web page (local-network addresses are refused)."""
    if urlparse(url).scheme not in ("http", "https") or not _public_host(url):
        return {"url": url, "error": "Only public http(s) pages can be fetched."}
    if wiki := re.match(r"https?://(\w+)\.(?:m\.)?wikipedia\.org/wiki/([^#?]+)", url):
        return _wikipedia(url, wiki.group(1), wiki.group(2), max_chars)
    try:
        r = _get(url)
    except RuntimeError as e:
        return {"url": url, "error": str(e)}
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        return {"url": url, "error": f"Could not load the page: {_why(e)}."}
    soup = BeautifulSoup(r.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]):
        tag.decompose()
    root = soup.find("article") or soup.find("main") or soup.body or soup
    text = "\n".join(p.get_text(" ", strip=True) for p in root.find_all(["h1", "h2", "h3", "p", "li"]))
    title = soup.title.get_text(strip=True) if soup.title else url
    return {"url": str(r.url), "title": title, "text": text[:max_chars]}

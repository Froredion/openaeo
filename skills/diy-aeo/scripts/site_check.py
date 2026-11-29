#!/usr/bin/env python3
"""Free technical AEO checks for one domain. Standard library only.

Usage: python3 site_check.py example.com [--pricing /pricing] [--out aeo/site-check.json]
"""
import argparse
import gzip
import json
import re
import ssl
import sys
import urllib.error
import urllib.request
import zlib
from html.parser import HTMLParser

BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

# robots.txt tokens to check, and whether each one fetches pages at answer time.
ROBOTS_TOKENS = {
    "OAI-SearchBot": "search", "ChatGPT-User": "search", "GPTBot": "training",
    "PerplexityBot": "search", "Perplexity-User": "search",
    "Claude-SearchBot": "search", "Claude-User": "search", "ClaudeBot": "training",
    "Google-Extended": "training", "Bingbot": "search", "Applebot-Extended": "training",
}

# User agents used to test whether a CDN or firewall treats AI crawlers differently.
CRAWLER_UAS = {
    "OAI-SearchBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; OAI-SearchBot/1.0; +https://openai.com/searchbot",
    "GPTBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.1; +https://openai.com/gptbot",
    "PerplexityBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)",
    "ClaudeBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ClaudeBot/1.0; +claudebot@anthropic.com)",
}

CTX = ssl.create_default_context()


def fetch(url, ua=BROWSER_UA, limit=5_000_000, tries=2):
    """Return (status, headers, text, final_url). status is None when the request never got an answer."""
    for attempt in range(tries):
        result = _fetch_once(url, ua, limit)
        if result[0] is not None:
            return result
    return result


def _fetch_once(url, ua, limit):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "*/*",
                                               "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=CTX) as r:
            body = r.read(limit)
            if r.headers.get("Content-Encoding") == "gzip" or body[:2] == b"\x1f\x8b":
                try:
                    # decompressobj tolerates a body cut off at the read limit; gzip.decompress doesn't.
                    body = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(body)
                except Exception:
                    pass
            return r.status, dict(r.headers), body.decode("utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        body = e.read(200_000).decode("utf-8", "replace") if e.fp else ""
        return e.code, dict(e.headers or {}), body, url
    except Exception as e:  # network error, TLS, timeout
        return None, {}, f"ERROR: {e}", url


class TextAndMeta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text, self.skip, self.jsonld, self.canonical, self.robots = [], 0, [], None, ""
        self._in_ld = False
        self._ld_buf = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript", "svg", "template"):
            self.skip += 1
            if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
                self._in_ld, self._ld_buf = True, []
        if tag == "link" and (a.get("rel") or "").lower() == "canonical":
            self.canonical = a.get("href")
        if tag == "meta" and (a.get("name") or "").lower() in ("robots", "googlebot"):
            self.robots += " " + (a.get("content") or "").lower()

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg", "template"):
            self.skip = max(0, self.skip - 1)
            if tag == "script" and self._in_ld:
                self.jsonld.append("".join(self._ld_buf))
                self._in_ld = False

    def handle_data(self, data):
        if self._in_ld:
            self._ld_buf.append(data)
        elif not self.skip:
            self.text.append(data)


def parse_html(html):
    p = TextAndMeta()
    try:
        p.feed(html)
    except Exception:
        pass
    text = re.sub(r"\s+", " ", " ".join(p.text)).strip()
    types = set()
    for blob in p.jsonld:
        try:
            data = json.loads(blob)
        except Exception:
            continue
        stack = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, dict):
                t = item.get("@type")
                if isinstance(t, list):
                    types.update(map(str, t))
                elif t:
                    types.add(str(t))
                stack.extend(v for v in item.values() if isinstance(v, (dict, list)))
    return text, sorted(types), p.canonical


def page_meta(html):
    p = TextAndMeta()
    try:
        p.feed(html)
    except Exception:
        pass
    text = re.sub(r"\s+", " ", " ".join(p.text)).strip()
    return len(text), p.canonical, p.robots


def norm(url):
    url = (url or "").split("#")[0].split("?")[0].rstrip("/").lower()
    return re.sub(r"^https?://(www\.)?", "", url)


def crawl(urls, limit):
    # Short paths first: marketing pages usually sit near the root.
    urls = list(dict.fromkeys(urls))
    picked = (urls[:2] + sorted(urls[2:], key=lambda u: (u.count("/"), len(u))))[:limit]
    rows, problems, unreachable = [], [], []
    for u in picked:
        status, headers, html, final = fetch(u)
        if status is None:
            unreachable.append(f"{u}: {html.removeprefix('ERROR: ')}")
            rows.append({"url": u, "status": None, "error": html})
            continue
        h = {k.lower(): v for k, v in headers.items()}
        chars, canonical, robots = page_meta(html) if status == 200 else (0, None, "")
        noindex = "noindex" in robots or "noindex" in (h.get("x-robots-tag") or "").lower()
        row = {"url": u, "status": status, "text_chars": chars, "canonical": canonical, "noindex": noindex}
        rows.append(row)
        if status != 200:
            problems.append(f"{u} returned {status}.")
            continue
        if noindex:
            problems.append(f"{u} has a noindex tag, so search engines and AI search won't show it.")
        if not canonical:
            problems.append(f"{u} has no canonical tag.")
        elif norm(canonical) != norm(final):
            problems.append(f"{u} has a canonical pointing to a different page ({canonical}).")
        if chars < 200:
            problems.append(f"{u} has only {chars} characters of text in its raw HTML (needs JavaScript to show content).")
    return rows, problems, unreachable


def robots_rules(robots_txt):
    """Return {lowercased agent: [(allow?, path), ...]} from a robots.txt."""
    groups, current, last_was_agent = {}, [], False
    for raw in robots_txt.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, val = [s.strip() for s in line.split(":", 1)]
        key = key.lower()
        if key == "user-agent":
            if not last_was_agent:
                current = []
            current.append(val.lower())
            groups.setdefault(val.lower(), [])
            last_was_agent = True
        elif key in ("allow", "disallow"):
            last_was_agent = False
            for agent in current:
                groups[agent].append((key == "allow", val))
        else:
            last_was_agent = False
    return groups


def blocked(groups, token, path="/"):
    rules = groups.get(token.lower())
    if rules is None:
        rules = groups.get("*", [])
    best = None  # longest matching rule wins; Allow wins ties
    for allow, rule_path in rules:
        if rule_path == "":
            continue
        pattern = re.escape(rule_path).replace(r"\*", ".*")
        if pattern.endswith(r"\$"):
            pattern = pattern[:-2] + "$"
        if re.match(pattern, path):
            if best is None or len(rule_path) > len(best[1]) or (len(rule_path) == len(best[1]) and allow):
                best = (allow, rule_path)
    return bool(best and not best[0])


def looks_challenged(status, headers, body):
    h = {k.lower(): v for k, v in headers.items()}
    if status in (403, 429, 503):
        return True
    if "cf-mitigated" in h:
        return True
    return bool(re.search(r"just a moment|attention required|verify you are human|captcha", body[:5000], re.I))


def sitemap_info(base, robots_txt):
    urls = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", robots_txt) or [base + "/sitemap.xml"]
    seen, locs, lastmods, children_read, all_locs, errors, found = set(), 0, [], 0, [], [], []
    queue = list(urls)
    while queue and children_read < 8:
        sm = queue.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        status, _, body, _ = fetch(sm)
        children_read += 1
        if status is None:
            errors.append(f"{sm}: {body.removeprefix('ERROR: ')}")
            continue
        if status != 200:
            continue
        found.append(sm)
        if "<sitemapindex" in body:
            queue.extend(re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", body))
            continue
        entries = re.findall(r"<url>(.*?)</url>", body, re.S)
        locs += len(entries)
        for e in entries:
            m_loc = re.search(r"<loc>\s*([^<\s]+)", e)
            if m_loc:
                all_locs.append(m_loc.group(1))
            m = re.search(r"<lastmod>\s*([^<\s]+)", e)
            if m:
                lastmods.append(m.group(1)[:10])
    return {
        "sitemaps_found": found,
        "fetch_errors": errors,
        "urls_counted": locs,
        "urls_with_lastmod": len(lastmods),
        "newest_lastmod": max(lastmods) if lastmods else None,
        "distinct_lastmod_dates": len(set(lastmods)),
        "note": "counted from up to 8 sitemap files" if children_read >= 8 else "",
    }, all_locs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("domain")
    ap.add_argument("--pricing", default="/pricing", help="path of the pricing page")
    ap.add_argument("--crawl", type=int, default=0, help="also check up to N pages from the sitemap")
    ap.add_argument("--out")
    args = ap.parse_args()

    domain = re.sub(r"^https?://", "", args.domain).strip("/")
    base = "https://" + domain
    report, problems = {"domain": domain}, []

    # Homepage as a browser
    status, headers, html, final_url = fetch(base + "/")
    if status is None:
        print(f"Couldn't reach {base}: {html.removeprefix('ERROR: ')}")
        print("Check the domain and your internet connection. Nothing was checked, so nothing here says the site has a problem.")
        return 2
    unreachable = []
    text, schema_types, canonical = parse_html(html) if status == 200 else ("", [], None)
    report["homepage"] = {"status": status, "final_url": final_url,
                          "raw_html_text_chars": len(text), "schema_types": schema_types,
                          "canonical": canonical}
    if status != 200:
        problems.append(f"Homepage returned {status} to a normal browser request.")
    else:
        if len(text) < 500:
            problems.append(f"Homepage raw HTML has only {len(text)} characters of text. "
                            "AI crawlers that don't run JavaScript see an almost empty page.")
        if not schema_types:
            problems.append("No JSON-LD schema on the homepage (Organization / SoftwareApplication).")
        if not canonical:
            problems.append("No canonical tag on the homepage.")

    # robots.txt
    r_status, _, robots_txt, _ = fetch(base + "/robots.txt")
    if r_status is None:
        unreachable.append(f"{base}/robots.txt: {robots_txt.removeprefix('ERROR: ')}")
    robots_txt = robots_txt if r_status == 200 else ""
    groups = robots_rules(robots_txt)
    report["robots_txt"] = {"status": r_status, "blocked_from_homepage": {}}
    for token, kind in ROBOTS_TOKENS.items():
        is_blocked = blocked(groups, token)
        report["robots_txt"]["blocked_from_homepage"][token] = is_blocked
        if is_blocked and kind == "search":
            problems.append(f"robots.txt blocks {token}, which fetches pages when answering. That engine can't read the site.")

    # CDN / firewall: same homepage as AI crawler user agents
    report["crawler_fetch"] = {}
    browser_ok = status == 200
    for name, ua in CRAWLER_UAS.items():
        c_status, c_headers, c_body, _ = fetch(base + "/", ua=ua)
        if c_status is None:
            report["crawler_fetch"][name] = {"status": None, "error": c_body}
            unreachable.append(f"homepage as {name}: {c_body.removeprefix('ERROR: ')}")
            continue
        challenged = looks_challenged(c_status, c_headers, c_body)
        report["crawler_fetch"][name] = {"status": c_status, "challenged": challenged}
        if browser_ok and challenged:
            problems.append(f"Homepage loads for a browser but {name} gets status {c_status} or a challenge page. "
                            "The CDN or firewall is blocking it even if robots.txt allows it.")

    # llms.txt
    l_status, _, l_body, _ = fetch(base + "/llms.txt", limit=500_000)
    has_llms = l_status == 200 and not l_body.lstrip().lower().startswith(("<!doctype", "<html"))
    report["llms_txt"] = {"status": l_status, "present": has_llms,
                          "lines": len(l_body.splitlines()) if has_llms else 0}

    # Pricing page
    p_status, _, p_html, p_url = fetch(base + args.pricing)
    p_text = parse_html(p_html)[0] if p_status == 200 else ""
    prices = re.findall(r"(?:[$€£]\s?\d[\d,.]*|\d[\d,.]*\s?(?:USD|EUR|GBP))", p_text)
    report["pricing_page"] = {"url": p_url, "status": p_status, "raw_html_text_chars": len(p_text),
                              "prices_in_raw_html": prices[:12]}
    if p_status == 200 and not prices:
        problems.append(f"No prices found in the raw HTML of {args.pricing}. If the page shows prices, "
                        "they're in images or JavaScript, so AI can't quote them.")
    elif p_status is None:
        unreachable.append(f"{p_url}: {p_html.removeprefix('ERROR: ')}")
    elif p_status != 200:
        problems.append(f"{args.pricing} returned {p_status}. If pricing lives elsewhere, rerun with --pricing <path>.")

    # Sitemap
    report["sitemap"], sitemap_urls = sitemap_info(base, robots_txt)
    sm = report["sitemap"]
    unreachable.extend(sm["fetch_errors"])
    if sm["urls_counted"] == 0 and sm["fetch_errors"] and not sm["sitemaps_found"]:
        pass  # couldn't fetch it; reported under could_not_fetch, not as a site problem
    elif sm["urls_counted"] == 0:
        problems.append("No sitemap found (checked robots.txt and /sitemap.xml).")
    elif sm["urls_with_lastmod"] == 0:
        problems.append("Sitemap has no last-modified dates.")
    elif sm["distinct_lastmod_dates"] == 1 and sm["urls_counted"] > 20:
        problems.append("Every sitemap URL has the same last-modified date, so the dates carry no information.")

    if args.crawl:
        same_site = [u for u in sitemap_urls if norm(u).split("/")[0].endswith(domain.removeprefix("www."))]
        must = [base + "/", base + args.pricing]
        rows, crawl_problems, crawl_unreachable = crawl(must + [u for u in same_site if norm(u) not in {norm(m) for m in must}], args.crawl)
        report["crawl"] = rows
        problems.extend(crawl_problems)
        unreachable.extend(crawl_unreachable)

    report["problems"] = problems
    report["could_not_fetch"] = unreachable

    out = json.dumps(report, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(out)
    print(out if not args.out else f"Saved {args.out}")
    print("\nProblems found:" if problems else "\nNo problems found by the automatic checks.")
    for p in problems:
        print(" -", p)
    if unreachable:
        print("\nCouldn't fetch these (network errors or timeouts, not site problems; check them with curl or rerun):")
        for u in unreachable:
            print(" -", u)


if __name__ == "__main__":
    sys.exit(main())

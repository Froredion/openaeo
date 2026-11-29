#!/usr/bin/env python3
"""Find which tracked brands each AI answer names, in what order, and what it cites.

Usage: python3 score_answers.py aeo [--answers aeo/answers]
Reads aeo/brand.json, aeo/prompts.md and aeo/answers/<engine>/<id>.md.
Writes aeo/results.json (or results-<answers folder>.json with --answers).
After the first run, fill each answer's "recommended" list by hand (the brands the
answer actually recommends, in order). Rerunning keeps those lists and adds
recommendation rate, first place and share of voice to the summary.
"""
import argparse
import collections
import json
import os
import re
import sys
from urllib.parse import urlparse


def load_prompts(path):
    prompts = {}
    if not os.path.exists(path):
        return prompts
    for line in open(path, encoding="utf-8"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and re.fullmatch(r"[pb]\d+", cells[0]):
            prompts[cells[0]] = {
                "prompt": cells[1],
                "type": cells[2] if len(cells) > 2 else "",
                "words": cells[3] if len(cells) > 3 else "",
            }
    return prompts


def name_pattern(name):
    return re.compile(r"(?<![\w.-])" + re.escape(name) + r"(?![\w-])", re.I)


def domain_of(url):
    host = urlparse(url).netloc.lower().split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host


URL_RE = re.compile(r"https?://[^\s)\]>\"'<]+")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", help="the aeo/ folder")
    ap.add_argument("--answers", help="answers folder (default <folder>/answers)")
    ap.add_argument("--out", help="results file (default results.json, or results-<answers folder>.json)")
    args = ap.parse_args()

    brand = json.load(open(os.path.join(args.folder, "brand.json"), encoding="utf-8"))
    prompts = load_prompts(os.path.join(args.folder, "prompts.md"))
    answers_dir = args.answers or os.path.join(args.folder, "answers")
    if args.out:
        path = args.out
    elif args.answers:
        path = os.path.join(args.folder, f"results-{os.path.basename(os.path.normpath(answers_dir))}.json")
    else:
        path = os.path.join(args.folder, "results.json")
    kept = {}
    if os.path.exists(path):
        try:
            for r in json.load(open(path, encoding="utf-8")).get("answers", []):
                kept[(r.get("engine"), r.get("id"))] = r
        except Exception:
            sys.exit(f"{path} exists but isn't valid JSON. Fix or move it first; it may hold your hand-filled lists.")

    tracked = {brand["brand"]: {"domain": brand.get("domain", ""), "aliases": brand.get("aliases", [])}}
    for name, dom in (brand.get("competitors") or {}).items():
        tracked[name] = {"domain": dom, "aliases": []}
    patterns = {n: [name_pattern(n)] + [name_pattern(a) for a in v["aliases"]] for n, v in tracked.items()}
    own_domain = domain_of("https://" + re.sub(r"^https?://", "", brand.get("domain", "")))

    rows, skipped = [], []
    if not os.path.isdir(answers_dir):
        sys.exit(f"No answers folder at {answers_dir}")
    for engine in sorted(os.listdir(answers_dir)):
        edir = os.path.join(answers_dir, engine)
        if not os.path.isdir(edir):
            continue
        for fname in sorted(os.listdir(edir)):
            if not fname.endswith((".md", ".txt")):
                continue
            pid = os.path.splitext(fname)[0]
            if not re.fullmatch(r"[pb]\d+", pid):
                skipped.append(f"{engine}/{fname}")
                continue
            text = open(os.path.join(edir, fname), encoding="utf-8", errors="replace").read()
            # Match names in the prose only: blank out URLs so "loops.so/..." doesn't count as naming Loops.
            prose = URL_RE.sub(lambda m: " " * len(m.group(0)), text)
            firsts = {}
            for name, pats in patterns.items():
                hits = [m.start() for p in pats for m in p.finditer(prose)]
                if hits:
                    firsts[name] = min(hits)
            order = sorted(firsts, key=firsts.get)
            urls = sorted(set(u.rstrip(".,;:") for u in URL_RE.findall(text)))
            domains = sorted(set(domain_of(u) for u in urls if domain_of(u)))
            meta = prompts.get(pid, {})
            rows.append({
                "engine": engine, "id": pid, "prompt": meta.get("prompt", ""),
                "type": meta.get("type", "branded" if pid.startswith("b") else ""),
                "words": meta.get("words", ""),
                "named_in_order": order,
                "brand_named": brand["brand"] in firsts,
                "brand_position_among_named": (order.index(brand["brand"]) + 1) if brand["brand"] in firsts else None,
                "own_site_cited": any(d == own_domain or d.endswith("." + own_domain) for d in domains),
                "cited_domains": domains, "cited_urls": urls,
                "searched": bool(urls),
                "names_no_tracked_brand": not order,
                # Fill by hand: brands this answer recommends, in order. [] means it recommends none.
                "recommended": kept.get((engine, pid), {}).get("recommended"),
            })

    discovery = [r for r in rows if r["type"] != "branded"]

    def rate(rs, key):
        return f"{sum(1 for r in rs if r[key])}/{len(rs)}" if rs else "0/0"

    summary = {"answers": len(discovery), "brand_named": rate(discovery, "brand_named"),
               "own_site_cited": rate(discovery, "own_site_cited"),
               "named_first": f"{sum(1 for r in discovery if r['named_in_order'][:1] == [brand['brand']])}/{len(discovery)}",
               "by_engine": {}, "by_type": {}, "by_words": {}}
    for field, bucket in (("engine", "by_engine"), ("type", "by_type"), ("words", "by_words")):
        groups = collections.defaultdict(list)
        for r in discovery:
            groups[r[field] or "untagged"].append(r)
        summary[bucket] = {k: {"named": rate(v, "brand_named"), "own_site_cited": rate(v, "own_site_cited")}
                           for k, v in sorted(groups.items())}
    summary["times_named_per_brand"] = dict(collections.Counter(n for r in discovery for n in r["named_in_order"]).most_common())
    third_party = collections.Counter(d for r in discovery for d in r["cited_domains"]
                                      if not any(d == domain_of("https://" + v["domain"]) for v in tracked.values() if v["domain"]))
    summary["top_cited_third_party_domains"] = third_party.most_common(15)
    summary["answers_naming_no_tracked_brand"] = [f"{r['engine']}/{r['id']}" for r in discovery if r["names_no_tracked_brand"]]

    # Recommendation numbers, once the "recommended" lists are filled in by hand.
    filled = [r for r in discovery if isinstance(r["recommended"], list)]
    me = brand["brand"]
    for r in rows:
        rec = r["recommended"]
        r["label"] = (None if not isinstance(rec, list) else
                      "recommended" if me in rec else "mentioned" if r["brand_named"] else "not_named")
    summary["recommended_lists_filled"] = f"{len(filled)}/{len(discovery)}"
    if filled:
        all_recs = collections.Counter(b for r in filled for b in r["recommended"])
        total = sum(all_recs.values())
        mine = [r for r in filled if me in r["recommended"]]
        summary["brand_recommended"] = f"{len(mine)}/{len(filled)}"
        summary["brand_mentioned_not_recommended"] = f"{sum(1 for r in filled if r['label'] == 'mentioned')}/{len(filled)}"
        summary["brand_recommended_first"] = f"{sum(1 for r in filled if r['recommended'][:1] == [me])}/{len(filled)}"
        summary["brand_positions_when_recommended"] = [f"{r['recommended'].index(me) + 1} of {len(r['recommended'])}" for r in mine]
        summary["share_of_voice"] = {b: f"{100 * c / total:.1f}%" for b, c in all_recs.most_common()} if total else {}
        summary["recommended_no_vendor"] = [f"{r['engine']}/{r['id']}" for r in filled if not r["recommended"]]
        for field, bucket in (("engine", "by_engine"), ("type", "by_type"), ("words", "by_words")):
            for k, v in summary[bucket].items():
                grp = [r for r in filled if (r[field] or "untagged") == k]
                v["recommended"] = f"{sum(1 for r in grp if me in r['recommended'])}/{len(grp)}"
    summary["skipped_files"] = skipped

    out = {"brand": brand["brand"], "summary": summary, "answers": rows}
    json.dump(out, open(path, "w", encoding="utf-8"), indent=2)

    print(f"{'engine':<10} {'id':<5} {'type':<12} {'words':<9} {'pos':<4} {'cited':<6} named (first-mention order)")
    for r in rows:
        pos = str(r["brand_position_among_named"] or "-")
        print(f"{r['engine']:<10} {r['id']:<5} {r['type']:<12} {r['words']:<9} {pos:<4} "
              f"{'yes' if r['own_site_cited'] else 'no':<6} {', '.join(r['named_in_order']) or '(none tracked)'}")
    print("\nDiscovery answers:", summary["answers"], "| brand named:", summary["brand_named"],
          "| own site cited:", summary["own_site_cited"], "| named first:", summary["named_first"])
    print("Times named:", summary["times_named_per_brand"])
    print("Top third-party domains cited:", summary["top_cited_third_party_domains"][:10])
    if skipped:
        print("Skipped (ids must be p01.. or b01..):", ", ".join(skipped))
    if len(filled) < len(discovery):
        print(f"\nSaved {path}. {len(discovery) - len(filled)} of {len(discovery)} answers still need their "
              "'recommended' list: read each answer and list the brands it recommends, in order ([] for none). "
              "Then run this again; your lists are kept.")
    else:
        print(f"\nSaved {path}. Recommended: {summary['brand_recommended']} | first: {summary['brand_recommended_first']} "
              f"| share of voice: {summary['share_of_voice'].get(me, '0%')}")


if __name__ == "__main__":
    main()

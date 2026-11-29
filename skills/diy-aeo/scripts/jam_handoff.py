#!/usr/bin/env python3
"""Turn a diy-aeo audit folder into a Jam agent-connect setup request.

Usage: python3 jam_handoff.py aeo > aeo/jam-onboarding.json
Builds the JSON only. It sends nothing. See references/jam.md for the next step.
Field rules follow https://docs.spreadjam.com/onboard-with-your-agent/agent-connect
"""
import json
import os
import re
import sys

PERSONA = {"best": "discoverer", "howto": "discoverer", "persona": "buyer", "price": "buyer",
           "alternatives": "competitor", "vs": "competitor", "branded": "branded"}
TOPIC = {"best": "Best tools", "howto": "How-to", "persona": "Use cases", "price": "Pricing",
         "alternatives": "Alternatives", "vs": "Comparisons", "branded": "Brand"}


def load_prompts(path):
    rows = []
    for line in open(path, encoding="utf-8"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and re.fullmatch(r"[pb]\d+", cells[0]):
            ptype = cells[2] if len(cells) > 2 and cells[2] else ("branded" if cells[0].startswith("b") else "best")
            rows.append((cells[1], ptype))
    return rows


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 jam_handoff.py <aeo folder>")
    folder = sys.argv[1]
    brand = json.load(open(os.path.join(folder, "brand.json"), encoding="utf-8"))
    domain = re.sub(r"^https?://", "", brand["domain"]).strip("/")

    description = brand.get("description") or f"{brand['brand']}: {brand.get('sells', '').strip()}. Built for {brand.get('buyers', '').strip()}."
    description = description.strip()[:2000]
    warnings = []
    if len(description) < 20:
        warnings.append("description is under 20 characters; add 'description' to brand.json")

    audiences = brand.get("audiences") or [{"title": "Main buyers", "blurb": brand.get("buyers", "")}]
    if not brand.get("audiences"):
        warnings_pre = ["no 'audiences' in brand.json: sent one audience called 'Main buyers'; add 1-5 named audiences for better prompts"]
    else:
        warnings_pre = []
    audiences = audiences[:5]

    competitors = []
    for name, dom in (brand.get("competitors") or {}).items():
        dom = re.sub(r"^https?://", "", dom or "").strip("/").split("/")[0]
        if dom and dom.removeprefix("www.") == domain.removeprefix("www."):
            continue
        if dom and len(dom.removeprefix("www.").split(".")) > 2:
            warnings.append(f"{name}'s domain {dom} looks like part of a bigger site; Jam may count every mention of that site as {name}. Check it on the review page.")
        competitors.append({"name": name, "domain": dom} if dom else {"name": name})
    competitors = competitors[:25]

    prompts, seen = [], set()
    for text, ptype in load_prompts(os.path.join(folder, "prompts.md")):
        key = text.lower()
        if key in seen or not (8 <= len(text) <= 300):
            if not (8 <= len(text) <= 300):
                warnings.append(f"skipped a prompt outside 8-300 characters: {text[:40]}")
            continue
        seen.add(key)
        prompts.append({"text": text, "topic": TOPIC.get(ptype, "General"), "persona": PERSONA.get(ptype, "discoverer")})

    onboarding = {"site": domain, "brandName": brand["brand"], "description": description,
                  "audience": audiences, "competitors": competitors, "prompts": prompts}
    if (brand.get("market") or "").upper() == "US":
        onboarding["locale"] = "us-en"
    else:
        warnings.append(f"market is '{brand.get('market', '')}', not US: no locale sent; pick the market on the review page")
    if len(prompts) > 50:
        warnings.append(f"{len(prompts)} prompts: pick a plan with at least that many prompts on the review page")
    if brand.get("not_confused_with"):
        warnings.append("set the 'not confused with' names on the Jam review page or with PATCH /v1/brand later")

    print(json.dumps({"agentName": "diy-aeo skill", "onboarding": onboarding}, indent=2))
    for w in warnings_pre + warnings:
        print("warning:", w, file=sys.stderr)


if __name__ == "__main__":
    main()

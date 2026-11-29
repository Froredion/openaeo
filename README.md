# openaeo

A free skill for Claude Code (and other coding agents) that walks you through doing AEO yourself: how your product shows up when buyers ask ChatGPT, Claude, Gemini, Perplexity and Google AI, why competitors get recommended instead, and what to fix.

No API keys, no paid tools, no dashboard. Your agent does the thinking and the checking. You paste in the AI answers by hand, because the consumer apps are what your buyers actually use.

## What it does

| Step | What happens |
|---|---|
| Prompts | Builds 20 to 30 questions your buyers ask AI, in their words and in your category's words, split by persona, budget, country, use case, "best X", "alternatives to", "X vs Y" and price. Branded questions stay out of the score. |
| Answers | Runs every question through Claude automatically and gives you a paste pack for ChatGPT, Gemini, Perplexity, Google AI Mode and Copilot. Spot checks compare app answers with API answers, and one country with another. |
| Score | Separates mentions, citations and actual recommendations. Records your position in each answer, share of voice against each competitor, competitors you weren't tracking, and questions where nobody gets recommended. |
| Accuracy | Checks what AI says about your prices, plans and features against your live site, catches answers that confuse you with another company, and traces each wrong claim to the page it came from. |
| Why competitors win | Compares the competitor pages AI cites with yours, checks what ranks on Google for the same questions, finds the lists, Reddit threads and YouTube videos that name competitors and not you, and lines up your descriptions on G2, GitHub, Crunchbase and Wikipedia. |
| Site | Checks robots.txt for AI crawlers, whether your CDN blocks them anyway, pages that need JavaScript, prices and limits as text, schema, canonicals, noindex tags, llms.txt and sitemap dates, and crawls a sample of your pages. |
| Devtools | Tests whether a coding agent recommends your product, can install it from your docs alone, and what outdated code it writes from memory. Flags old package versions in examples. |
| Fixes | A ranked fix list where every fix points to its evidence, then drafts: buyer-question pages, honest vs and alternatives pages, original data ideas, correction and outreach emails, profile text, docs updates. Edits your site's code on a branch if you say yes. |
| Measure | Sets up AI referral tracking in GA4 or PostHog, a "how did you hear about us" option and signup attribution. |
| Rerun | Saves everything so you can rerun the same questions after shipping and see what moved. |

## Install (Claude Code)

In Claude Code, run:

```
/plugin marketplace add wespreadjam/openaeo
/plugin install openaeo@jam
```

Then ask: "run an OpenAEO audit for example.com". Or type `/openaeo:openaeo`.

Or from your terminal:

```bash
claude plugin marketplace add wespreadjam/openaeo
claude plugin install openaeo@jam
```

Other agents: clone this repo, point your agent at `skills/openaeo/SKILL.md` and ask it to follow it.

The helper scripts need Python 3 and nothing else.

## What it doesn't do

This is one manual pass. It doesn't run hundreds of prompts on a schedule, collect answers from every engine automatically, keep history and charts, or write and open pull requests for the fixes while you sleep. If you want that on autopilot, that's what [Jam](https://www.spreadjam.com/?utm_source=openaeo&utm_medium=github) does. At the end of an audit, the skill can set Jam up with your exact prompts and competitors in one link, with a 14-day free trial.

## License

MIT

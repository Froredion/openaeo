# Measuring business impact

Visibility without signups is a chart, not a channel. Set up these four, in order of effort.

## 1. AI referral traffic

Visits that come from AI assistants carry a referrer from their sites. Track these domains: `chatgpt.com`, `chat.openai.com`, `perplexity.ai`, `gemini.google.com`, `copilot.microsoft.com`, `claude.ai`.

- **GA4:** Admin → Data display → Channel groups → create a new channel group, add a channel "AI assistants" with the condition "Source matches regex" `chatgpt\.com|chat\.openai\.com|perplexity\.ai|gemini\.google\.com|copilot\.microsoft\.com|claude\.ai`, and move it above "Referral". Reports then show AI visits separately.
- **PostHog:** filter or break down `$referring_domain` by the same list, save it as an insight, and add it to a dashboard.
- **Plausible, Fathom, Vercel Analytics:** filter the referrer or source by the same domains.

Ask the user which tool they use, and give the exact steps for that one. If you can't check the current menus in their tool, say the menu names may have moved.

Note for the user: many AI visits arrive with no referrer (copied links, app traffic), so this undercounts.

## 2. "How did you hear about us"

Add "ChatGPT / AI assistant" as an option to the signup, demo or onboarding form's "how did you hear about us" field, plus a free-text box. Self-reported source catches the visits the referrer misses.

## 3. Signups and demos from AI

Tie the AI referral channel to the conversion event they already track (signup, demo booked, trial started). In GA4, mark that event as a key event and compare it by channel. In PostHog, build a funnel from `$pageview` with an AI referring domain to the signup event.

## 4. The softer signals

Branded search impressions in Google Search Console, and direct traffic. Both tend to rise when AI names a brand more often, but both have other causes too. Use them as supporting evidence, never as proof on their own.

## Write it down

Add a "Measurement" section to `aeo/report.md`: what's tracked now, where, and the baseline numbers for the last 30 days, so the rerun can compare.

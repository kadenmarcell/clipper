---
name: scout
description: Check the creators in the clipper allowlist for new uploads and stream VODs worth clipping, and suggest which to process first. Use when the user asks "what should I clip today", "any new streams", or wants a daily clipping run.
---

# Scout

1. Call `creators_list`. Skip anyone with `permission_status: denied`. List creators with permission (`clipping_program`, `permission`, `public_ok`) first.
2. For each creator, call `recent_videos` with their channel listing, limit 5:
   - YouTube uploads: `https://www.youtube.com/@<handle>/videos`
   - YouTube streams: `https://www.youtube.com/@<handle>/streams`
   - Twitch: `https://www.twitch.tv/<login>/videos?filter=archives`
   - Kick: `https://kick.com/<slug>/videos` (best effort, may fail)
3. Keep items from the last ~3 days, or the window the user gives. Prefer:
   - Long streams (more moments to choose from) and videos with high views for the channel.
   - Event content: big collabs, launches, reactions to news.
   - Fresh items. Clips posted within 24–48 hours of a stream do best, because fans are searching for them.
4. Present a short ranked list: creator, title, age, length, views, and why it's worth processing.
5. Offer to run **find-moments** on the top pick, or on all of them one after another.

Fast clippers win on the biggest streams, so it's worth running this daily.

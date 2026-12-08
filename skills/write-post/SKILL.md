---
name: write-post
description: Write the post text for a rendered clip — TikTok caption, YouTube Shorts title and description, hashtags, a pinned-comment idea and the creator credit — and save it next to the clip. Use after rendering a clip or when the user asks for captions/titles/hashtags for a clip.
---

# Write post

Inputs: the clip's `.json` sidecar from `render_clip`. It has the title, channel, source URL, start timestamp, hook, transcript, and credit.

Write a `<clip-name>.post.md` file next to the clip containing:

```
## TikTok
Caption: <one punchy line, ≤150 chars, can use 1–2 emoji> 
Hashtags: <3–5: creator name, game/topic, #clips or #streamer, one broad niche tag>
Credit line (in caption): 🎥 <credit>

## YouTube Shorts
Title: <≤70 chars, no ALL CAPS, no fake claims>
Description:
<one sentence of context>
Full video: <source URL with timestamp>
All credit to <credit>. Clipped with permission / under <creator>'s clipping program   ← only if creators.yaml says so
#shorts #<creator> #<topic>

## Pinned comment idea
<a question that invites replies, e.g. "Was this skill or luck?">
```

Rules:
- **Always credit the creator** and link the source on YouTube. This is the single biggest factor in the account looking legit rather than like a reupload farm.
- Say "with permission" or "clipping program" only when `permission_status` supports it. Never claim permission you don't have.
- No misleading titles, no "link in bio" money promises, no engagement bait like "follow or bad luck".
- Match the creator's audience language (gaming, podcast, IRL) without inventing slang.

Finally, show the user the TikTok caption and Shorts title in chat so they can copy them.

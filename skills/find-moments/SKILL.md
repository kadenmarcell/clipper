---
name: find-moments
description: Find the most-watched / most-hyped moments in a YouTube video, Twitch VOD or Kick VOD (or a local video file) and return a ranked shortlist of clip candidates with timestamps, preview links and why each one works. Use when the user pastes a video/VOD link and wants highlights, "the best parts", clip ideas, or "what should I clip".
---

# Find moments

Goal: turn one long video into a short, honest list of moments that will work as a 20–60 s vertical clip.

## Steps

1. **Info + permission.** Call the clipper `get_video_info` tool with the URL. Tell the user, in one line, the title, channel, length, and `creator_permission.permission_status`.
   - `denied`: stop. Say the creator asked not to be clipped.
   - `unknown`: warn once that clips may get claimed. Suggest checking whether the creator runs a clipping program, then recording it with `creators_upsert`. Then continue.
2. **Signals.** Call `collect_signals`. Long Twitch VODs can take a few minutes because chat is downloading, so tell the user that before calling. Relay the `report` in plain words: which signals worked, and which were skipped and why. Twitch clip view counts need `TWITCH_CLIENT_ID`/`TWITCH_CLIENT_SECRET`, and the README shows how to set them.
3. **Rank.** Call `rank_moments`:
   - `top_n`: 10. `clip_seconds`: 45 (30 for fast-paced gaming, 60 for stories and podcasts).
   - Streams: `skip_intro_seconds`: 300, to skip "starting soon" screens.
   - If only the `audio` signal exists, rank 15 instead, since audio alone is noisy.
4. **Judge.** For the top 6–10 candidates, look at what actually happens. Delegate this to the `highlighter` agent when there are more than 4 candidates; otherwise do it inline:
   - `get_transcript` for `[start - 15, end + 10]`
   - `get_chat_excerpt` for `[peak - 10, peak + 25]`, if chat exists
   - Keep a moment only if it is **self-contained**: a viewer with no context gets it within the first 3 seconds, and it has a clear payoff (a punchline, a reveal, a fail, a clutch play, a strong reaction, or a hot take).
   - Drop moments that are loud but empty: ads, sponsor reads, intro and outro music, AFK screens, or chat spam about something off-screen.
5. **Present** a compact table, best first:

   | # | Time | What happens | Why it works | Signals | Preview |
   |---|------|--------------|--------------|---------|---------|

   Under the table, list the suggested exact `start`–`end` (seconds) and a draft hook (8 words or fewer) for each keeper.
6. Ask which ones to render, or offer to "render the top 3". Rendering uses the `make-clips` skill.

## When something fails
Call the clipper `doctor` tool, passing the video URL, and relay each PROBLEM with its `fix` in plain words. Don't guess at fixes: yt-dlp, Deno and Python come bundled with the plugin, so never tell the user to install yt-dlp.

## Notes
- The score is relative within one video: a "1.0" is the best moment *of this video*, not a guaranteed viral hit.
- YouTube "Most Replayed" (`heatmap`) is the most reliable signal. Twitch clips weighted by views come second.
- Never invent what happens in a moment. If the transcript is empty (music or gameplay only), say so and rely on chat or audio, or ask the user to check the preview link.

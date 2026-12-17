---
name: make-clips
description: Render finished vertical (1080x1920) clips for TikTok and YouTube Shorts from chosen moments — tight sentence-aligned cuts, burned-in word-timed captions, a hook title and a creator credit. Use after find-moments, or when the user gives a video link plus timestamps to clip.
---

# Make clips

## For each chosen moment

1. **Get the words.** Call `get_transcript` for `[start - 15, end + 15]`. With `transcriber="auto"`, YouTube videos use YouTube's own captions, which is fast and needs no download. Use `transcriber="whisper"` when you need punctuation-accurate local transcription, or when captions are missing or wrong. If the moment came from somewhere other than `find-moments`, call `get_video_info` first to get the job id and permission status.
2. **Pick exact boundaries** using the absolute-second timestamps in the transcript lines:
   - **Start** about 0.3 s before the first word of the *setup* line. Never start mid-sentence. Skip filler ("so uh, anyway").
   - **End** about 0.5–1.5 s after the payoff or reaction lands. Cut while it's still funny; don't let it trail off.
   - Aim for **20–45 s**. Go up to 60 s only if the story needs it. TikTok and Shorts reward rewatches, and short clips loop better.
   - If the payoff only works with earlier context, either include the context or skip the moment.
3. **Write the hook**: 8 words or fewer, shown for the first 3 s. It must be **true to the clip**. Curiosity is fine ("He didn't know chat could hear him"); lies or bait the clip doesn't pay off are not, because they hurt retention and trust. No emoji in the hook, since they get stripped from burned-in text. Put emoji in the post caption instead.
4. **Pick a layout**:
   - `stack` for facecam-plus-gameplay streams. The creator's `facecam_box` in creators.yaml sets the crop.
   - `center-crop` for a single talking head or podcast. Set `crop_x` toward the speaker.
   - `blur-pad` when unsure, or for wide shots where cropping would lose the action.
5. **Render.** Call `render_clip` with `job`, `start`, `end`, `hook`, `layout`, and a short `name` (e.g. `streamer-clutch-1v4`).
   - Leave `credit` empty to use the creator's credit line from creators.yaml.
6. **Check the result.** Read back the returned `transcript` and `duration`. If the first or last words are cut off, adjust by about 0.5 s and render again. If it returned a `warning`, relay it.
7. If any tool fails, call `doctor` with the video URL and relay its fixes. Ask the user to run `prepare_transcriber` once if Whisper times out on its first run.
8. Run the **write-post** skill for each clip, then list the file paths.

## Stack layout setup
If a creator's facecam isn't set, render one test clip with `blur-pad` and ask the user where the facecam is (top-left, top-right, and so on). Save it with `creators_upsert(handle, layout="stack", facecam_box=[x, y, w, h])` using fractions of the frame. A top-right corner cam is usually around `[0.75, 0.0, 0.25, 0.28]`.

## Caption style overrides (`caption_style`)
`{"font": "Montserrat ExtraBold", "size": 82, "highlight": "FFE11A", "uppercase": true, "max_words": 3, "margin_v": 640}`. Keep one style across the account, because a consistent look builds recognition.

## Gambling streams (extra rules)
TikTok bans gambling promotion, and YouTube age-restricts gambling content and removes videos that show or name unapproved casino sites. For gambling-stream moments:
- Clip the **reaction**, not the casino. Use `center-crop` on the facecam, or `stack` with a small game area.
- Check the transcript and cut out any line naming a casino site or reading a promo or affiliate code. Avoid frames with casino logos or URLs.
- The hook is about the human moment ("He lost it all in 10 seconds"). Never frame it as winning money.
- Never put promo codes or casino links in captions. Warn the user if a gambling clip can't be made without showing casino branding.

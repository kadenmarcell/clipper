# Clipper: find the best moments, make vertical clips, inside Claude

A Claude Code plugin for running a clipping account. Paste a YouTube video, Twitch VOD or Kick VOD link and Claude will:

1. **Find the most-watched or most-hyped moments.** It combines YouTube's *Most Replayed* graph, Twitch community clips weighted by views, chat-replay spikes (laughter, "CLIP IT", shock), and audio loudness.
2. **Judge them like an editor.** It reads the transcript and chat around each peak and keeps only moments that make sense on their own and have a payoff.
3. **Render 1080×1920 clips** for TikTok and YouTube Shorts: sentence-aligned cuts, word-by-word captions with the active word highlighted, a 3-second hook title, a creator credit, and loudness normalized to -14 LUFS.
4. **Write the post**: TikTok caption, Shorts title and description, hashtags, and credit.
5. **Keep you honest** with `creators.yaml`, which records who allows clipping. It warns on unknown creators and refuses ones marked `denied`.

Everything heavy runs locally and free: yt-dlp (with a bundled Deno runtime for YouTube), ffmpeg, and faster-whisper for transcription. For YouTube videos, transcripts come straight from YouTube's own word-timed captions when available, so no model is needed. Claude Code is the agent, so you don't need a separate API key.

---

## Install (once)

**1. Install Claude Code**: the desktop app or the CLI (<https://claude.com/claude-code>).

**2. Install ffmpeg and uv**

macOS:
```bash
brew install ffmpeg uv
```

Windows (PowerShell):
```powershell
winget install Gyan.FFmpeg astral-sh.uv
```

Linux:
```bash
sudo apt install ffmpeg && curl -LsSf https://astral.sh/uv/install.sh | sh
```

**3. Add the plugin.** In Claude Code, run:
```
/plugin marketplace add <your-github-username>/clipper
/plugin install clipper@clipper
```
Then restart Claude Code. The first tool call installs the Python dependencies automatically (one time, about a minute). The first transcription downloads the Whisper model (about 500 MB, one time).

### Optional settings
Put these in your shell profile, or in the `"env"` block of `~/.claude/settings.json`:

| Variable | What it does |
|---|---|
| `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET` | Adds Twitch clip view counts as a signal, the best one for Twitch. Create a free app at <https://dev.twitch.tv/console/apps> (OAuth redirect: `http://localhost`). |
| `CLIPPER_HOME` | Where jobs, clips and `creators.yaml` live. Default: `~/Clipper` |
| `CLIPPER_WHISPER_MODEL` | `small` (default), `medium` or `large-v3` (more accurate, slower), `base` (faster) |
| `CLIPPER_COOKIES_FROM_BROWSER` | `chrome`, `firefox`, `safari` or `edge`: use if YouTube says "Sign in to confirm you're not a bot" |
| `CLIPPER_MAX_AUDIO_HOURS` | Skip whole-VOD audio analysis above this length (default 4) |

---

## Use it

Just talk to Claude:

- "Find the best moments in https://www.twitch.tv/videos/123456789"
- "Render clips 1, 3 and 4"
- "What should I clip today?" runs the **scout** skill over your creators
- "Set up my clip account's profile" runs the **profile-setup** skill

Or call the skills directly: `/clipper:find-moments <url>`, `/clipper:make-clips`, `/clipper:write-post`, `/clipper:scout`, `/clipper:profile-setup`.

Finished clips land in `~/Clipper/jobs/<job>/clips/`, each with a `.json` sidecar and a `.post.md` holding ready-to-paste captions.

### Add your creators
Edit `~/Clipper/creators.yaml`, or tell Claude something like: *"Add xyz to my creators. They run a clipping program on Whop. Their facecam is top-right."*

---

## How "most viewed" is detected

| Signal | Source | Notes |
|---|---|---|
| Most Replayed | YouTube | The actual re-watch graph. Missing on new or low-view videos. |
| Community clips × views | Twitch (Helix API), Kick (best effort) | Where viewers clipped, and how much those clips were watched |
| Chat rate + hype | Twitch, YouTube stream replays, Kick (best effort) | Shifted about 7 s earlier, since chat reacts late |
| Audio loudness | Any | Screams, laughter, hype moments. Noisy alone. |

Signals are robust z-scored, weighted (heatmap 3.0, clips 2.5, chat hype 1.6, chat rate 1.2, audio 0.8), smoothed, and peak-picked at least 90 s apart. Then Claude reads the transcript to choose the final cut.

---

## Be smart about rights
Adding captions does **not** make a clip legally yours. The creator still owns the footage. Accounts that last:
- clip creators who **run clipping or reward programs** or have given permission (record it in `creators.yaml`),
- credit every clip and link the original,
- remove clips quickly when asked.

Clips of creators without permission can get claimed, struck, or flagged as reused content. Downloading may also be against a platform's terms. That decision is yours.

---

## Troubleshooting
**First step for any problem:** ask Claude to *"run the clipper doctor"*, or *"run the clipper doctor on <video link>"* to also test that video. It checks ffmpeg, YouTube downloading, transcription and disk space, and gives the exact fix for anything missing. Detailed errors are logged to `~/Clipper/clipper.log`.

- **Updating the plugin:** in Claude Code run `/plugin marketplace update clipper`, then `/plugin update clipper@clipper` (or uninstall and reinstall it), then restart Claude Code.
- **First clip is slow or times out:** ask Claude to *"prepare the transcriber"* once. It downloads the transcription model (~500 MB) ahead of time. YouTube videos with captions don't need it.
- **"Sign in to confirm you're not a bot"** (YouTube): set `CLIPPER_COOKIES_FROM_BROWSER=chrome`, or whichever browser you're logged into, and restart Claude Code.
- **Tool timed out on a long VOD**: raise `MCP_TOOL_TIMEOUT` (milliseconds), e.g. `"MCP_TOOL_TIMEOUT": "1800000"` in settings `env`.
- **Captions in the wrong font**: set `caption_style.font` to a font installed on your computer (e.g. "Montserrat ExtraBold").
- **Kick signals failed**: Kick has no public API and often blocks scripts. Ranking falls back to audio. Pasting a Kick clip list or using a downloaded file also works.
- **Already downloaded the video?** Give Claude the local file path instead of a URL.

## Develop
```bash
uv sync --extra dev
uv run pytest
```

# Changelog

## Unreleased

### Changed

- Page redesign: neutral light and dark themes that follow the system setting, Inter and JetBrains Mono
  served from `static/fonts` (no requests to Google Fonts), a blue accent, a visible focus ring,
  `aria-pressed` on the format and quality buttons, and reduced-motion support.
- `vercel.json` copies `static/` recursively so the font folder is deployed.

## 0.1.0 — 2026-12-15

First tagged release of Taureon, a small web page for downloading videos and audio with yt-dlp.

### Security

- **Option injection into yt-dlp.** The `url` from the request was appended to the yt-dlp command
  line unchecked, so a value like `--exec=<command>` was read as an option, and yt-dlp's `--exec`
  runs shell commands. `/api/info`, `/api/playlist` and `/api/download` now accept only absolute
  `http://` and `https://` links without whitespace or control characters (at most 2048
  characters), and the URL is passed after `--` so it can never be parsed as an option.
- Malformed request bodies (not JSON, not an object, a non-string `url`) now return 400 instead
  of a 500. A `format_id` must look like a real yt-dlp format id.

### Fixed

- Finished jobs and their files were never removed. They are now deleted after
  `JOB_TTL_SECONDS` (default one hour); running downloads are never dropped.

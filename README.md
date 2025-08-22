X (Twitter) Video Downloader — Textual TUI

Overview
- This repository provides a design strategy and a minimal Textual (Textualize) terminal UI skeleton for an X/Twitter video downloader.
- The TUI includes:
  - URL input field
  - Destination path input field
  - "Get Video Info" button
  - "Download" button
- The backend strategy uses yt-dlp for extraction and download (pluggable strategy layer).

Quick Start
1) Install dependencies (preferably in a virtual environment):
   pip install -r requirements.txt

2) Run the TUI:
   python run.py

3) Usage:
   - Paste the Tweet URL into the URL field.
   - Enter a destination directory path in the Destination field.
   - Press "Get Video Info" to fetch metadata (title, available formats, duration), or press "Download" to download the best video.

Notes
- This is a minimal skeleton. Production readiness requires robust auth handling, rate-limiting strategies, better error reporting, and tests.
- yt-dlp is used as the default strategy and may require updates depending on X/Twitter site changes.
- ffmpeg requirement: When available, the app downloads best video+audio and merges to MP4 using ffmpeg. If ffmpeg is missing, it will automatically fall back to downloading a single "best" format (no merge). To install ffmpeg:
  - macOS: brew install ffmpeg
  - Ubuntu/Debian: sudo apt-get install ffmpeg
  - Windows: Download a build from https://www.gyan.dev/ffmpeg/ and add ffmpeg/bin to your PATH

Design Summary
- UI (Textual):
  - Header, content area, Log panel, Footer.
  - Inputs: URL, Destination.
  - Buttons: Get Info, Download.
  - Non-blocking background tasks for network-bound operations via Textual’s worker API.
- Backend Strategy:
  - Interface-like functions in x_video_dl/backend.py to:
    - get_video_info(url)
    - download_video(url, dest_dir)
  - Default implementation uses yt-dlp; can be swapped out if policies or site structure change.
- Error Handling:
  - Validation on URL and destination path.
  - Friendly messages in the Log panel.
  - Exceptions captured and displayed without crashing the TUI.

Testing & Extensibility
- The UI is decoupled from the backend; you can replace yt-dlp with a different extractor.
- Consider adding unit tests for backend parsing and a smoke test for the TUI (Textual provides testing utilities).

License
- MIT (adjust as needed).

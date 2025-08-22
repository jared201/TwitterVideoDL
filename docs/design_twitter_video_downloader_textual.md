Design Strategy: X (Twitter) Video Downloader with Textual TUI

Goals
- Provide a terminal-based UI using Textual (Textualize) to download videos from X/Twitter.
- Required controls: URL input, Destination path input, "Get Video Info" button, "Download" button.
- Keep UI responsive using non-blocking tasks; centralize extraction logic via a pluggable backend strategy (default: yt-dlp).

Architecture Overview
1. UI Layer (Textual)
   - Screens/Widgets:
     - Header, Footer for standard layout.
     - Two Input widgets: url_input, dest_input.
     - Two Button widgets: get_info_btn, download_btn.
     - Log widget to display status, errors, and results.
   - Event Flow:
     - Button.Pressed -> Controller (within App) -> starts background worker (async) -> updates Log.
   - Validation:
     - URL required, must look like a Tweet URL (basic regex/heuristic).
     - Destination path must exist or be creatable; fallback to current directory.

2. Backend Strategy Layer
   - Functions:
     - get_video_info(url) -> {title, duration, formats, id}
     - download_video(url, dest_dir) -> path(s) of downloaded file(s)
   - Default Implementation (yt-dlp):
     - Info: use YoutubeDL(extract_flat=False, dump_single_json) behavior via extract_info(download=False).
     - Download: set outtmpl to dest_dir/%(title)s.%(ext)s and format to bestvideo+bestaudio/best.
   - Error Handling:
     - Capture ExtractorError and network errors; raise BackendError with user-friendly message.
   - Extensibility:
     - The backend module is the only place that depends on yt-dlp. Another strategy (e.g., API-based) can be swapped in.

3. Concurrency & Responsiveness
   - Use Textual's worker API (run_worker) to run async tasks without blocking the UI.
   - Emit log updates via call_from_thread or by posting messages to the app.

4. Security & Policy Considerations
   - Respect the platform’s Terms of Service.
   - Avoid storing credentials in plaintext.
   - This example assumes public tweets with extractable media and no authentication required.

5. User Experience Details
   - Disable buttons while an operation is running; re-enable when done.
   - Show clear progress messages.
   - On success: print destination file(s), title, and duration.
   - On failure: show concise error and hint to check URL, permissions, or connectivity.

6. Edge Cases
   - Private or deleted tweets -> present a clear message.
   - Multiple variants/resolutions -> show best available by default; optional future enhancement: a format selector.
   - Non-video tweets -> explain no video found.
   - Destination unwritable -> error and suggest alternate path.

7. Files Layout
   - run.py — entry point to start the Textual app.
   - x_video_dl/
     - __init__.py
     - ui.py — Textual app and widgets.
     - backend.py — Backend strategy for info/download (yt-dlp implementation).
   - requirements.txt — dependencies.
   - README.md — quick start and summary.

8. Future Enhancements
   - Add a selectable table of formats with resolution/bitrate.
   - Progress bar using yt-dlp hook callbacks.
   - Settings persistence for default destination path.
   - Unit tests for backend and Textual app smoke tests.

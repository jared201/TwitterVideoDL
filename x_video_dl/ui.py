from __future__ import annotations

import asyncio
import os
import re
import json
from typing import List

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Header, Footer, Input, Label, Log, Static, ProgressBar

from .backend import BackendError, get_video_info, download_video


TWEET_URL_RE = re.compile(r"https?://(www\.)?(twitter|x)\.com/.+/status/\d+(?:\?.*)?", re.IGNORECASE)


class XVideoDownloaderApp(App):
    CSS_PATH = None
    BINDINGS = [
        ("q", "quit", "Quit"),
    ]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Vertical(id="content", classes="content"):
            yield Label("X (Twitter) Video Downloader", id="title")
            with Horizontal(id="row_url"):
                yield Label("Tweet URL:", id="label_url")
                yield Input(placeholder="https://x.com/.../status/12345", id="url_input")
            with Horizontal(id="row_dest"):
                yield Label("Destination Path:", id="label_dest")
                yield Input(placeholder=os.getcwd(), id="dest_input")
            with Horizontal(id="row_buttons"):
                yield Button("Get Video Info", id="btn_info", variant="primary")
                yield Button("Download", id="btn_download", variant="success")
            yield Static("Progress:")
            yield ProgressBar(id="progress", total=100)
            yield Label("", id="progress_text")
            yield Static("Logs:")
            yield Log(id="log")
        yield Footer()

    def on_mount(self) -> None:
        # Prefill destination from config if available; otherwise use CWD
        try:
            cfg = _load_config()
            last_dest = cfg.get("last_destination") if isinstance(cfg, dict) else None
            if isinstance(last_dest, str) and last_dest.strip():
                self.query_one("#dest_input", Input).value = last_dest
            else:
                self.query_one("#dest_input", Input).value = os.getcwd()
        except Exception:
            self.query_one("#dest_input", Input).value = os.getcwd()
        # Initialize progress bar
        try:
            pb = self.query_one("#progress", ProgressBar)
            pb.update(progress=0)
            self.query_one("#progress_text", Label).update("Idle")
        except Exception:
            pass

    def _get_inputs(self) -> tuple[str, str]:
        url = self.query_one("#url_input", Input).value.strip()
        dest = self.query_one("#dest_input", Input).value.strip()
        return url, dest

    def _validate(self, url: str, dest: str) -> List[str]:
        errors: List[str] = []
        if not url:
            errors.append("URL is required.")
        elif not TWEET_URL_RE.match(url):
            errors.append("URL does not look like a Tweet link.")
        if dest and not os.path.isabs(dest):
            # allow relative, but normalize
            pass
        return errors

    async def _handle_get_info(self) -> None:
        log = self.query_one("#log", Log)
        url, dest = self._get_inputs()
        errs = self._validate(url, dest)
        if errs:
            for e in errs:
                log.write(f"[red]{e}")
            return
        btns = self.query("#btn_info, #btn_download").nodes
        for b in btns:
            b.disabled = True
        log.write("Fetching video info...")
        try:
            info = await get_video_info(url)
            log.write(f"[bold]Title:[/bold] {info.title}")
            if info.duration:
                log.write(f"Duration: {info.duration:.0f}s")
            if info.formats:
                best_count = len(info.formats)
                log.write(f"Formats available: {best_count}")
            else:
                log.write("No formats found.")
            log.write("Info retrieval complete.")
        except BackendError as e:
            log.write(f"[red]{e}")
        except Exception as e:  # unexpected safety
            log.write(f"[red]Unexpected error: {e}")
        finally:
            for b in btns:
                b.disabled = False

    def _format_size(self, bps: float | None) -> str:
        if not bps or bps <= 0:
            return "?" 
        units = ["B/s", "KB/s", "MB/s", "GB/s"]
        v = float(bps)
        idx = 0
        while v >= 1024 and idx < len(units) - 1:
            v /= 1024
            idx += 1
        return f"{v:.1f} {units[idx]}"

    def _format_eta(self, eta: float | None) -> str:
        if eta is None or eta < 0:
            return "?"
        m, s = divmod(int(eta), 60)
        h, m = divmod(m, 60)
        if h:
            return f"{h}h {m}m {s}s"
        if m:
            return f"{m}m {s}s"
        return f"{s}s"

    async def _handle_download(self) -> None:
        log = self.query_one("#log", Log)
        url, dest = self._get_inputs()
        errs = self._validate(url, dest)
        if errs:
            for e in errs:
                log.write(f"[red]{e}")
            return
        if not dest:
            dest = os.getcwd()
        else:
            try:
                os.makedirs(dest, exist_ok=True)
            except Exception as e:
                log.write(f"[red]Cannot create destination directory: {e}")
                return
        # Save last destination to config (best-effort)
        try:
            cfg = _load_config()
            if not isinstance(cfg, dict):
                cfg = {}
            cfg["last_destination"] = dest
            _save_config(cfg)
        except Exception:
            pass

        btns = self.query("#btn_info, #btn_download").nodes
        for b in btns:
            b.disabled = True
        # Reset progress visuals
        try:
            pb = self.query_one("#progress", ProgressBar)
            pb.update(progress=0)
            self.query_one("#progress_text", Label).update("Starting...")
        except Exception:
            pass

        log.write("Starting download...")

        def on_progress(info: dict):
            # Runs in executor thread; use call_from_thread to update UI safely
            def _apply():
                try:
                    pb = self.query_one("#progress", ProgressBar)
                    pct = info.get("percent")
                    status = info.get("status") or ""
                    if pct is not None:
                        pct = max(0.0, min(100.0, float(pct)))
                        pb.update(progress=int(pct))
                        speed_txt = self._format_size(info.get("speed"))
                        eta_txt = self._format_eta(info.get("eta"))
                        self.query_one("#progress_text", Label).update(f"{pct:.1f}% | {speed_txt} | ETA {eta_txt}")
                    else:
                        # Unknown total size
                        self.query_one("#progress_text", Label).update(f"{status}...")
                except Exception:
                    pass
            self.call_from_thread(_apply)

        try:
            files = await download_video(url, dest, progress_callback=on_progress)
            # Ensure 100% on finish if any file was downloaded
            try:
                pb = self.query_one("#progress", ProgressBar)
                pb.update(progress=100)
                self.query_one("#progress_text", Label).update("Completed")
            except Exception:
                pass

            if files:
                for f in files:
                    log.write(f"Saved: {f}")
            else:
                log.write("Download finished (file list not available).")
        except BackendError as e:
            log.write(f"[red]{e}")
        except Exception as e:
            log.write(f"[red]Unexpected error: {e}")
        finally:
            for b in btns:
                b.disabled = False

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn_info":
            await self._handle_get_info()
        elif event.button.id == "btn_download":
            await self._handle_download()


def run():
    app = XVideoDownloaderApp()
    app.run()


# --- Config helpers appended ---

def _get_config_path() -> str:
    """Return the path to the JSON config file for this app."""
    # Determine platform-appropriate base config directory
    base: str | None = None
    if os.name == "nt":
        base = os.getenv("APPDATA")
    else:
        base = os.getenv("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    if not base:
        base = os.path.expanduser("~/.config")
    app_dir = os.path.join(base, "TwitterVideoDL")
    return os.path.join(app_dir, "config.json")


def _load_config() -> dict:
    """Load config JSON; return empty dict on error or missing file."""
    path = _get_config_path()
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
    except Exception:
        pass
    return {}


def _save_config(cfg: dict) -> None:
    """Write config JSON; ignore errors silently."""
    try:
        path = _get_config_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass

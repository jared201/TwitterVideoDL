from __future__ import annotations

import asyncio
import os
import shutil
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

try:
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError, ExtractorError, PostProcessingError
except Exception:  # pragma: no cover - allow running without yt-dlp installed
    YoutubeDL = None  # type: ignore
    DownloadError = Exception  # type: ignore
    ExtractorError = Exception  # type: ignore
    PostProcessingError = Exception  # type: ignore


class BackendError(Exception):
    pass


@dataclass
class VideoFormat:
    itag: Optional[str]
    format_id: str
    ext: Optional[str]
    resolution: Optional[str]
    abr: Optional[float]
    vbr: Optional[float]


@dataclass
class VideoInfo:
    id: str
    title: str
    duration: Optional[float]
    formats: List[VideoFormat]


def _ensure_yt_dlp():
    if YoutubeDL is None:
        raise BackendError(
            "yt-dlp is not installed. Please install it with 'pip install yt-dlp' to use this feature."
        )


def _ffmpeg_available() -> bool:
    """Return True if ffmpeg and ffprobe binaries are available in PATH."""
    return bool(shutil.which("ffmpeg")) and bool(shutil.which("ffprobe"))


def _normalize_info(raw: Dict[str, Any]) -> VideoInfo:
    formats: List[VideoFormat] = []
    for f in raw.get("formats", []) or []:
        formats.append(
            VideoFormat(
                itag=str(f.get("itag")) if f.get("itag") is not None else None,
                format_id=str(f.get("format_id")),
                ext=f.get("ext"),
                resolution=f.get("resolution") or (f.get("height") and f"{f.get('height')}p"),
                abr=f.get("abr"),
                vbr=f.get("vbr"),
            )
        )
    return VideoInfo(
        id=str(raw.get("id")),
        title=str(raw.get("title", "Untitled")),
        duration=raw.get("duration"),
        formats=formats,
    )


async def get_video_info(url: str) -> VideoInfo:
    """Return metadata about the video at the URL."""
    _ensure_yt_dlp()

    def _extract() -> VideoInfo:
        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "noplaylist": True,
            "extract_flat": False,
        }
        try:
            with YoutubeDL(ydl_opts) as ydl:  # type: ignore[arg-type]
                info = ydl.extract_info(url, download=False)
                if not info:
                    raise BackendError("No information could be extracted for this URL.")
                return _normalize_info(info)
        except (ExtractorError, DownloadError) as e:
            raise BackendError(f"Failed to extract video info: {e}") from e
        except Exception as e:  # unexpected
            raise BackendError(f"Unexpected error while getting video info: {e}") from e

    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _extract)


async def download_video(url: str, dest_dir: str, progress_callback: Optional[callable] = None) -> List[str]:
    """Download the best available video to dest_dir. Returns list of file paths.

    progress_callback, if provided, will be called with a dict containing:
      - status: str (e.g., 'downloading', 'finished')
      - percent: Optional[float] (0..100), if total size is known
      - eta: Optional[float] (seconds)
      - speed: Optional[float] (bytes/sec)
      - filename: Optional[str]
    """
    _ensure_yt_dlp()

    if not dest_dir:
        dest_dir = os.getcwd()
    else:
        os.makedirs(dest_dir, exist_ok=True)

    downloaded: List[str] = []

    def _emit_progress(d: Dict[str, Any]):
        if progress_callback is None:
            return
        status = d.get("status")
        downloaded_bytes = d.get("downloaded_bytes") or 0
        total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
        percent = (downloaded_bytes / total * 100.0) if total else None
        progress_callback(
            {
                "status": status,
                "percent": percent,
                "eta": d.get("eta"),
                "speed": d.get("speed"),
                "filename": d.get("filename") or d.get("tmpfilename"),
            }
        )

    def _progress_hook(d: Dict[str, Any]):
        # relay progress updates
        if d.get("status") == "downloading":
            _emit_progress(d)
        elif d.get("status") == "finished":
            filename = d.get("filename")
            if filename:
                downloaded.append(filename)
            _emit_progress(d)

    def _download() -> List[str]:
        ffmpeg_ok = _ffmpeg_available()
        # If ffmpeg is not available, fall back to a single-file best format to avoid merge step.
        format_str = "bestvideo+bestaudio/best" if ffmpeg_ok else "best"
        ydl_opts: Dict[str, Any] = {
            "quiet": True,
            "noplaylist": True,
            "outtmpl": os.path.join(dest_dir, "%(title)s.%(ext)s"),
            "format": format_str,
            "progress_hooks": [_progress_hook],
        }
        if ffmpeg_ok:
            ydl_opts["merge_output_format"] = "mp4"
            ydl_opts["prefer_ffmpeg"] = True
        try:
            with YoutubeDL(ydl_opts) as ydl:  # type: ignore[arg-type]
                ydl.download([url])
            return downloaded or []
        except PostProcessingError as e:
            # Provide a clearer guidance if ffmpeg is missing
            raise BackendError(
                "Post-processing failed (likely missing ffmpeg). Please install ffmpeg and ffprobe. "
                "Mac: 'brew install ffmpeg' | Ubuntu/Debian: 'sudo apt-get install ffmpeg' | "
                "Windows: https://www.gyan.dev/ffmpeg/"
            ) from e
        except (ExtractorError, DownloadError) as e:
            raise BackendError(f"Failed to download video: {e}") from e
        except Exception as e:
            raise BackendError(f"Unexpected error during download: {e}") from e

    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _download)

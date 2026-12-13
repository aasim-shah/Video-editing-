"""Thin, dependable wrappers around ffmpeg / ffprobe."""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = ROOT / "assets" / "fonts"
MODELS_DIR = ROOT / "models"

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
# RGB -> video must use the BT.709 matrix the files are tagged with. ffmpeg's default for RGB input is BT.601, and
# phones/browsers decode by the tag, so an untagged conversion shifts every colour (brand red #DC2626 played back
# as an orange #EA3521).
TO_BT709 = "scale=out_color_matrix=bt709:out_range=tv"
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus"}


class StudioError(RuntimeError):
    """An error worth showing to the person running the edit."""


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise StudioError(f"{tool} is not installed. Run scripts/setup.sh first.")


def run(cmd: list[str], *, quiet: bool = True, input_bytes: bytes | None = None) -> subprocess.CompletedProcess:
    """Run a command, raising StudioError with ffmpeg's own message on failure."""
    proc = subprocess.run(cmd, input=input_bytes, capture_output=True,
                          stdin=None if input_bytes is not None else subprocess.DEVNULL)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        tail = "\n".join(err[-15:])
        raise StudioError(f"Command failed: {' '.join(cmd[:6])} ...\n{tail}")
    if not quiet and proc.stderr:
        print(proc.stderr.decode("utf-8", "replace"))
    return proc


@dataclass
class MediaInfo:
    path: Path
    kind: str  # video | audio | image
    duration: float
    width: int = 0
    height: int = 0
    fps: float = 0.0
    has_audio: bool = False
    has_video: bool = False
    rotation: int = 0
    transfer: str = ""          # colour transfer, e.g. arib-std-b67 (HLG) / smpte2084 (PQ) for HDR

    @property
    def is_hdr(self) -> bool:
        return self.transfer in ("arib-std-b67", "smpte2084")

    @property
    def display_size(self) -> tuple[int, int]:
        """Width/height as the viewer sees it (phone videos are often stored rotated)."""
        if self.rotation in (90, 270, -90):
            return self.height, self.width
        return self.width, self.height

    def to_dict(self) -> dict:
        w, h = self.display_size
        return {
            "path": str(self.path), "kind": self.kind, "duration": round(self.duration, 3),
            "width": w, "height": h, "fps": round(self.fps, 3),
            "has_audio": self.has_audio, "has_video": self.has_video,
        }


def _ratio(value: str | None) -> float:
    if not value or value in ("0/0", "N/A"):
        return 0.0
    if "/" in value:
        a, b = value.split("/", 1)
        return float(a) / float(b) if float(b) else 0.0
    return float(value)


_probe_cache: dict[tuple[str, float], MediaInfo] = {}


def probe(path: str | Path) -> MediaInfo:
    path = Path(path)
    if not path.exists():
        raise StudioError(f"File not found: {path}")
    key = (str(path.resolve()), path.stat().st_mtime)
    if key in _probe_cache:
        return _probe_cache[key]
    out = run([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_streams", "-show_format", str(path),
    ]).stdout
    data = json.loads(out)
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration") or 0.0)
    ext = path.suffix.lower()
    is_still = v is not None and (ext in IMAGE_EXT or v.get("codec_name") in ("png", "mjpeg", "webp", "bmp")
                                  and duration < 0.1)
    if ext in IMAGE_EXT or is_still:
        kind = "image"
    elif v is not None and v.get("disposition", {}).get("attached_pic") != 1:
        kind = "video"
    elif a is not None:
        kind = "audio"
    else:
        raise StudioError(f"No usable audio or video in {path}")

    rotation = 0
    if v is not None:
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rotation = int(sd["rotation"]) % 360
        tags = v.get("tags", {}) or {}
        if "rotate" in tags:
            rotation = int(tags["rotate"]) % 360

    info = MediaInfo(
        path=path,
        kind=kind,
        duration=duration if kind != "image" else 0.0,
        width=int(v.get("width", 0)) if v else 0,
        height=int(v.get("height", 0)) if v else 0,
        fps=_ratio(v.get("avg_frame_rate") or v.get("r_frame_rate")) if v and kind == "video" else 0.0,
        has_audio=a is not None,
        has_video=v is not None and kind != "audio",
        rotation=rotation,
        transfer=(v.get("color_transfer") or "") if v else "",
    )
    _probe_cache[key] = info
    return info


def to_sdr_filters(info: "MediaInfo") -> list[str]:
    """Tone-map HDR (iPhone HLG / Dolby Vision base layer, PQ) to standard Rec.709 so colours and
    brightness look right on every phone. Returns [] for normal footage."""
    if not info.is_hdr:
        return []
    return ["zscale=t=linear:npl=203", "format=gbrpf32le", "zscale=p=bt709",
            "tonemap=tonemap=hable:desat=0", "zscale=t=bt709:m=bt709:r=tv", "format=yuv420p"]


def font_file(family: str) -> Path | None:
    """Map a font family (as used in plans / ASS styles) to its bundled file."""
    table = {
        "montserrat": "Montserrat-ExtraBold.ttf",
        "anton": "Anton-Regular.ttf",
        "archivo black": "ArchivoBlack-Regular.ttf",
        "bebas neue": "BebasNeue-Regular.ttf",
        "playfair display": "PlayfairDisplay.ttf",
        "permanent marker": "PermanentMarker-Regular.ttf",
        "space mono": "SpaceMono-Bold.ttf",
        "manrope": "Manrope-Variable.ttf",
    }
    name = table.get(family.lower())
    if name and (FONTS_DIR / name).exists():
        return FONTS_DIR / name
    return None

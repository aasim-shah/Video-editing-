import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIXTURES = ROOT / "tests" / "fixtures"

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args], check=True)


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    """Small synthetic media: a talking-head-like clip with a moving face, b-roll, music and a photo."""
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    d = tmp_path_factory.mktemp("media")
    photo = FIXTURES / "astronaut.jpg"
    ff("-f", "lavfi", "-i", "color=c=0x404850:s=640x360:r=30:d=3", "-loop", "1", "-i", str(photo),
       "-f", "lavfi", "-i", "sine=f=200:d=3", "-filter_complex",
       "[1:v]scale=230:-1[p];[0:v][p]overlay=x='60+250*t/3':y=60:shortest=1[v];"
       "[2:a]volume='if(lt(mod(t,1),0.7),0.6,0)':eval=frame[a]",
       "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-t", "3",
       str(d / "talk.mp4"))
    ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=2", "-f", "lavfi", "-i", "sine=f=440:d=2",
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(d / "broll.mp4"))
    ff("-f", "lavfi", "-i", "sine=f=220:d=8", "-c:a", "aac", str(d / "music.m4a"))
    shutil.copy(photo, d / "photo.jpg")
    (d / "caps.srt").write_text("1\n00:00:00,100 --> 00:00:01,500\nHello and welcome back\n\n"
                                "2\n00:00:01,600 --> 00:00:03,000\nthis is a test edit\n")
    return d

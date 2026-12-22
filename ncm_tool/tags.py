"""Write title / artist / album / cover from NCM metadata into the decrypted file."""
import urllib.request
from typing import Optional

from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1, ID3NoHeaderError

COVER_TIMEOUT = 15


def image_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    return "image/jpeg"


def artists_of(meta: dict) -> list:
    """meta['artist'] is [[name, id], ...]."""
    return [a[0] for a in meta.get("artist") or [] if a and a[0]]


def fetch_cover(url: str) -> Optional[bytes]:
    """Fallback when the file has no embedded cover. Network errors are not fatal."""
    if not url:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=COVER_TIMEOUT) as r:
            return r.read()
    except OSError:
        return None


def _tag_flac(path: str, meta: dict, cover: Optional[bytes]) -> None:
    audio = FLAC(path)
    if meta.get("musicName"):
        audio["title"] = meta["musicName"]
    if artists_of(meta):
        audio["artist"] = artists_of(meta)
    if meta.get("album"):
        audio["album"] = meta["album"]
    if cover and not audio.pictures:
        pic = Picture()
        pic.type, pic.mime, pic.desc, pic.data = 3, image_mime(cover), "Cover (front)", cover
        audio.add_picture(pic)
    audio.save()


def _tag_mp3(path: str, meta: dict, cover: Optional[bytes]) -> None:
    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()
    if meta.get("musicName"):
        tags.setall("TIT2", [TIT2(encoding=3, text=meta["musicName"])])
    if artists_of(meta):
        tags.setall("TPE1", [TPE1(encoding=3, text=artists_of(meta))])
    if meta.get("album"):
        tags.setall("TALB", [TALB(encoding=3, text=meta["album"])])
    if cover and not tags.getall("APIC"):
        tags.add(APIC(encoding=3, mime=image_mime(cover), type=3, desc="Cover (front)", data=cover))
    tags.save(path)


def write_tags(path: str, meta: dict, cover: Optional[bytes]) -> None:
    if path.endswith(".flac"):
        _tag_flac(path, meta, cover)
    elif path.endswith(".mp3"):
        _tag_mp3(path, meta, cover)
    else:
        raise ValueError(f"unsupported format: {path}")

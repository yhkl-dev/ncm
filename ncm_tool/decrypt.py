"""NCM container parsing and decryption.

Layout: magic(8) gap(2) key_len(4) key meta_len(4) meta crc(4) gap(1)
        cover_frame_len(4) image_len(4) image [padding to cover_frame_len] audio...
"""
import base64
import json
import os
import struct
from dataclasses import dataclass, field
from typing import Optional

from Crypto.Cipher import AES

MAGIC = b"CTENFDAM"
CORE_KEY = bytes.fromhex("687A4852416D736F356B496E62617857")
META_KEY = bytes.fromhex("2331346C6A6B5F215C5D2630553C2728")
KEY_PREFIX = b"neteasecloudmusic"
META_PREFIX_LEN = len(b"163 key(Don't modify):")
CHUNK = 256 * 1024  # multiple of 256 so the key stream lines up with every chunk


class NcmFormatError(ValueError):
    """The file is not a valid .ncm container."""


@dataclass(frozen=True)
class NcmInfo:
    meta: dict
    cover: Optional[bytes]
    audio_offset: int
    key_stream: bytes = field(repr=False)

    @property
    def audio_format(self) -> Optional[str]:
        return self.meta.get("format")


@dataclass(frozen=True)
class DumpResult:
    path: str
    meta: dict
    cover: Optional[bytes]
    skipped: bool


def _unpad(data: bytes) -> bytes:
    return data[: -data[-1]]


def _read_exact(f, n: int) -> bytes:
    data = f.read(n)
    if len(data) != n:
        raise NcmFormatError("unexpected end of file")
    return data


def _read_u32(f) -> int:
    return struct.unpack("<I", _read_exact(f, 4))[0]


def build_key_box(key: bytes) -> bytearray:
    """RC4-style key scheduling used by NCM."""
    box = bytearray(range(256))
    last = 0
    for i in range(256):
        last = (box[i] + last + key[i % len(key)]) & 0xFF
        box[i], box[last] = box[last], box[i]
    return box


def build_key_stream(box: bytearray) -> bytes:
    """NCM's stream repeats every 256 bytes; byte p uses j = (p + 1) & 0xff."""
    out = bytearray(256)
    for p in range(256):
        j = (p + 1) & 0xFF
        out[p] = box[(box[j] + box[(box[j] + j) & 0xFF]) & 0xFF]
    return bytes(out)


def xor_chunk(chunk: bytes, key_stream: bytes) -> bytes:
    """XOR a chunk that starts at a 256-byte aligned audio offset."""
    stream = (key_stream * (len(chunk) // 256 + 1))[: len(chunk)]
    n = int.from_bytes(chunk, "big") ^ int.from_bytes(stream, "big")
    return n.to_bytes(len(chunk), "big")


def _read_key(f) -> bytes:
    raw = bytes(b ^ 0x64 for b in _read_exact(f, _read_u32(f)))
    key = _unpad(AES.new(CORE_KEY, AES.MODE_ECB).decrypt(raw))
    if not key.startswith(KEY_PREFIX):
        raise NcmFormatError("bad key block")
    return key[len(KEY_PREFIX):]


def _read_meta(f) -> dict:
    length = _read_u32(f)
    if length == 0:
        return {}
    raw = bytes(b ^ 0x63 for b in _read_exact(f, length))
    plain = _unpad(AES.new(META_KEY, AES.MODE_ECB).decrypt(base64.b64decode(raw[META_PREFIX_LEN:])))
    text = plain.decode("utf-8")
    return json.loads(text[text.index(":") + 1:])  # strip "music:" / "dj:"


def read_ncm(path: str) -> NcmInfo:
    with open(path, "rb") as f:
        if _read_exact(f, 8) != MAGIC:
            raise NcmFormatError(f"not an ncm file: {path}")
        f.seek(2, os.SEEK_CUR)
        key_stream = build_key_stream(build_key_box(_read_key(f)))
        meta = _read_meta(f)
        f.seek(5, os.SEEK_CUR)  # crc32 + 1 gap byte
        frame_len = _read_u32(f)
        image_len = _read_u32(f)
        cover = _read_exact(f, image_len) if image_len else None
        f.seek(max(frame_len - image_len, 0), os.SEEK_CUR)
        return NcmInfo(meta=meta, cover=cover, audio_offset=f.tell(), key_stream=key_stream)


def _sniff_format(head: bytes) -> str:
    if head.startswith(b"fLaC"):
        return "flac"
    if head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "mp3"
    raise NcmFormatError("unknown audio format after decryption")


def dump(path: str, output_dir: str, overwrite: bool = False) -> DumpResult:
    """Decrypt `path` into `output_dir`, keeping the base name. Returns where it went."""
    info = read_ncm(path)
    stem = os.path.splitext(os.path.basename(path))[0]
    with open(path, "rb") as src:
        src.seek(info.audio_offset)
        first = xor_chunk(src.read(CHUNK), info.key_stream)
        fmt = info.audio_format or _sniff_format(first)
        out_path = os.path.join(output_dir, f"{stem}.{fmt}")
        if os.path.exists(out_path) and not overwrite:
            return DumpResult(out_path, info.meta, info.cover, skipped=True)
        tmp_path = out_path + ".part"
        try:
            with open(tmp_path, "wb") as dst:
                dst.write(first)
                for chunk in iter(lambda: src.read(CHUNK), b""):
                    dst.write(xor_chunk(chunk, info.key_stream))
            os.replace(tmp_path, out_path)
        except BaseException:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
    return DumpResult(out_path, info.meta, info.cover, skipped=False)

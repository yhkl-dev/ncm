"""Build .ncm files for tests (the inverse of ncm_tool.decrypt)."""
import base64
import json
import struct

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

from ncm_tool.decrypt import CORE_KEY, KEY_PREFIX, MAGIC, META_KEY, build_key_box, build_key_stream, xor_chunk


def build_ncm(audio: bytes, meta: dict, cover: bytes = b"", rc4_key: bytes = b"0123456789abcdef" * 4,
              frame_padding: int = 0) -> bytes:
    key_block = bytes(b ^ 0x64 for b in AES.new(CORE_KEY, AES.MODE_ECB).encrypt(pad(KEY_PREFIX + rc4_key, 16)))
    meta_plain = ("music:" + json.dumps(meta, ensure_ascii=False)).encode()
    meta_enc = b"163 key(Don't modify):" + base64.b64encode(AES.new(META_KEY, AES.MODE_ECB).encrypt(pad(meta_plain, 16)))
    meta_block = bytes(b ^ 0x63 for b in meta_enc)
    stream = build_key_stream(build_key_box(rc4_key))
    return b"".join([
        MAGIC, b"\x00\x00",
        struct.pack("<I", len(key_block)), key_block,
        struct.pack("<I", len(meta_block)), meta_block,
        b"\x00" * 4, b"\x00",
        struct.pack("<I", len(cover) + frame_padding), struct.pack("<I", len(cover)), cover, b"\x00" * frame_padding,
        xor_chunk(audio, stream),
    ])

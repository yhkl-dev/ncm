import os
import pathlib

import pytest
from mutagen.flac import FLAC
from mutagen.id3 import ID3

from ncm_tool import NcmFormatError, dump, read_ncm
from ncm_tool.cli import main
from ncm_tool.decrypt import build_key_box, xor_chunk
from tests.ncm_builder import build_ncm

FIX = pathlib.Path(__file__).parent / "fixtures"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
META = {"musicName": "夜空中最亮的星", "artist": [["逃跑计划", 1], ["客串", 2]], "album": "世界", "format": "flac",
        "albumPic": ""}


def write(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data)
    return str(p)


def legacy_xor(data: bytes, rc4_key: bytes) -> bytes:
    """Byte-by-byte loop from the original main.py, used as the reference."""
    box = build_key_box(rc4_key)
    out = bytearray(data)
    for start in range(0, len(out), 0x8000):
        for i in range(1, min(0x8000, len(out) - start) + 1):
            j = i & 0xFF
            out[start + i - 1] ^= box[(box[j] + box[(box[j] + j) & 0xFF]) & 0xFF]
    return bytes(out)


def test_fast_xor_matches_original_algorithm():
    key = bytes(range(1, 61))
    data = os.urandom(0x8000 * 2 + 777)
    from ncm_tool.decrypt import build_key_stream
    assert xor_chunk(data, build_key_stream(build_key_box(key))) == legacy_xor(data, key)


def test_flac_roundtrip_with_tags_and_embedded_cover(tmp_path):
    audio = (FIX / "silence.flac").read_bytes()
    src = write(tmp_path, "song.ncm", build_ncm(audio, META, cover=PNG))
    assert main(["-p", src, "-o", str(tmp_path / "out")]) == 0
    out = tmp_path / "out" / "song.flac"
    f = FLAC(str(out))
    assert f["title"] == ["夜空中最亮的星"]
    assert f["artist"] == ["逃跑计划", "客串"]
    assert f["album"] == ["世界"]
    assert f.pictures[0].data == PNG and f.pictures[0].mime == "image/png"


def test_mp3_with_cover_frame_padding(tmp_path):
    audio = (FIX / "silence.mp3").read_bytes()
    meta = {**META, "format": "mp3"}
    src = write(tmp_path, "a.ncm", build_ncm(audio, meta, cover=b"\xff\xd8jpeg", frame_padding=13))
    res = dump(src, str(tmp_path))
    assert pathlib.Path(res.path).read_bytes() == audio
    from ncm_tool import write_tags
    write_tags(res.path, res.meta, res.cover)
    tags = ID3(res.path)
    assert str(tags["TIT2"]) == "夜空中最亮的星"
    assert tags.getall("APIC")[0].mime == "image/jpeg"


def test_format_sniffed_when_meta_has_none(tmp_path):
    audio = (FIX / "silence.flac").read_bytes()
    src = write(tmp_path, "x.ncm", build_ncm(audio, {"musicName": "x"}))
    assert dump(src, str(tmp_path)).path.endswith("x.flac")


def test_existing_output_is_skipped(tmp_path):
    audio = (FIX / "silence.flac").read_bytes()
    src = write(tmp_path, "s.ncm", build_ncm(audio, META))
    (tmp_path / "s.flac").write_bytes(b"keep")
    assert dump(src, str(tmp_path)).skipped
    assert (tmp_path / "s.flac").read_bytes() == b"keep"


def test_not_ncm_raises(tmp_path):
    with pytest.raises(NcmFormatError):
        read_ncm(write(tmp_path, "bad.ncm", b"hello world, not ncm"))


def test_truncated_file_raises(tmp_path):
    data = build_ncm(b"fLaC" + b"\x00" * 100, META)
    with pytest.raises(NcmFormatError):
        read_ncm(write(tmp_path, "t.ncm", data[:40]))


def test_cli_returns_nonzero_and_continues_on_failure(tmp_path, capsys):
    inbox = tmp_path / "in"
    inbox.mkdir()
    (inbox / "bad.ncm").write_bytes(b"garbage")
    (inbox / "good.ncm").write_bytes(build_ncm((FIX / "silence.flac").read_bytes(), META))
    assert main(["-p", str(inbox), "-o", str(tmp_path / "out")]) == 1
    assert (tmp_path / "out" / "good.flac").exists()
    assert "1/2 converted" in capsys.readouterr().out
    assert not list((tmp_path / "out").glob("*.part"))

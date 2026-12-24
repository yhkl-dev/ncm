"""Command line entry: convert every .ncm in a folder (or a single file)."""
import argparse
import os
import sys

from ncm_tool.decrypt import dump
from ncm_tool.tags import fetch_cover, write_tags


def _inputs(path: str) -> list:
    if os.path.isfile(path):
        return [path]
    return sorted(os.path.join(path, f) for f in os.listdir(path) if f.lower().endswith(".ncm"))


def convert(path: str, output_dir: str, overwrite: bool = False, fetch_missing_cover: bool = True) -> str:
    result = dump(path, output_dir, overwrite=overwrite)
    if result.skipped:
        return f"skip (exists): {result.path}"
    cover = result.cover or (fetch_cover(result.meta.get("albumPic", "")) if fetch_missing_cover else None)
    write_tags(result.path, result.meta, cover)
    return f"ok: {path} -> {result.path}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Convert NCM files to flac/mp3 with tags and cover")
    parser.add_argument("-p", "--path", required=True, help="an .ncm file or a folder of them")
    parser.add_argument("-o", "--output", required=True, help="output folder")
    parser.add_argument("--overwrite", action="store_true", help="replace existing output files")
    parser.add_argument("--no-download-cover", action="store_true",
                        help="do not download the cover when the file has none embedded")
    args = parser.parse_args(argv)

    os.makedirs(args.output, exist_ok=True)
    files = _inputs(args.path)
    failed = 0
    for path in files:
        try:
            print(convert(path, args.output, args.overwrite, not args.no_download_cover))
        except Exception as e:  # keep going, report at the end
            failed += 1
            print(f"error: {path}: {e}", file=sys.stderr)
    print(f"{len(files) - failed}/{len(files)} converted")
    return 1 if failed else 0

# ncm

Convert NetEase Cloud Music `.ncm` files to plain `flac` / `mp3`, with title, artist, album and cover written into the file.

## Install

```
pip install -r requirements.txt
# or, to get an `ncm` command:
pip install .
```

## Usage

```
python main.py -p <.ncm file or folder> -o <output folder>

example:
    python main.py -p D:\CloudMusic\VipSongsDownload -o D:\CloudMusic\
```

Options:

- `--overwrite` replace output files that already exist (default: skip them)
- `--no-download-cover` only use the cover embedded in the `.ncm`; never download it

The exit code is `1` when any file failed, so the command can be used in scripts.

## Tests

```
pip install pytest
python -m pytest tests
```

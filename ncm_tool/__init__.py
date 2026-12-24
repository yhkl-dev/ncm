"""Decrypt NetEase Cloud Music .ncm files and tag the result."""
from ncm_tool.decrypt import DumpResult, NcmFormatError, dump, read_ncm
from ncm_tool.tags import write_tags

__all__ = ["DumpResult", "NcmFormatError", "dump", "read_ncm", "write_tags"]

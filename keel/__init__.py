"""keel: the read and write front door to a keel-kb knowledge base."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("keel-kb")
except PackageNotFoundError:  # a source checkout run without an install
    __version__ = "0.0.0+source"

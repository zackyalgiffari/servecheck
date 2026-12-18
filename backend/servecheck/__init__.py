"""ServeCheck: pick the cheapest GPU that meets an LLM serving latency target."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("servecheck")
except PackageNotFoundError:  # running from a source tree without installing
    __version__ = "0.0.0+unknown"

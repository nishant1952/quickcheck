"""
Logging utility for QuickCheck

Supports 3 logging levels via LOG_LEVEL environment variable:
- MINIMAL: Only essential output (progress bars, final summary)
- NORMAL: Key milestones and important information (default)
- DEBUG: All detailed logs including iteration-by-iteration progress
"""
import os
from enum import Enum
from rich.console import Console

console = Console()


class LogLevel(Enum):
    MINIMAL = 0
    NORMAL = 1
    DEBUG = 2


# Get log level from environment, default to NORMAL
_log_level_str = os.getenv('LOG_LEVEL', 'NORMAL').upper()
_log_level_map = {
    'MINIMAL': LogLevel.MINIMAL,
    'NORMAL': LogLevel.NORMAL,
    'DEBUG': LogLevel.DEBUG,
}
CURRENT_LOG_LEVEL = _log_level_map.get(_log_level_str, LogLevel.MINIMAL)


def log_minimal(message: str, **kwargs):
    """Always shown - critical information only"""
    if CURRENT_LOG_LEVEL.value >= LogLevel.MINIMAL.value:
        console.print(message, **kwargs)


def log_normal(message: str, **kwargs):
    """Shown at NORMAL and DEBUG levels - key milestones"""
    if CURRENT_LOG_LEVEL.value >= LogLevel.NORMAL.value:
        console.print(message, **kwargs)


def log_debug(message: str, **kwargs):
    """Shown only at DEBUG level - detailed iteration info"""
    if CURRENT_LOG_LEVEL.value >= LogLevel.DEBUG.value:
        console.print(message, **kwargs)

"""Build the lichess-bot config and read secrets from the environment."""

import copy
import os
from pathlib import Path

from vektr_ops.book import book_path

SYZYGY_FILES = 290  # 145 .rtbw + 145 .rtbz: every 3-, 4- and 5-piece table


def bot_threads(env: dict[str, str]) -> int:
    """`VEKTR_BOT_THREADS` as an int of at least 1; anything else means 1."""
    try:
        return max(1, int(env.get("VEKTR_BOT_THREADS", "1")))
    except ValueError:
        return 1


def syzygy_count(bot_dir: Path) -> int:
    """Number of Syzygy table files in `<bot_dir>/syzygy` (0 when it is missing)."""
    directory = bot_dir / "syzygy"
    if not directory.is_dir():
        return 0
    return sum(1 for f in directory.iterdir() if f.suffix in (".rtbw", ".rtbz"))


def render(
    template: dict,
    *,
    engine_dir: str,
    engine_name: str,
    hash_mb: int,
    threads: int = 1,
    bot_dir: Path,
) -> dict:
    """Fill the machine-specific values into a copy of the template.

    The book and the Syzygy tables are absolute paths under `bot_dir`; each local source
    is switched off unless its files are all there. The online tablebase stays as in the
    template.

    The token is never written here; the bridge reads it from LICHESS_BOT_TOKEN.
    """
    config = copy.deepcopy(template)
    config["engine"]["dir"] = engine_dir
    config["engine"]["name"] = engine_name
    config["engine"]["uci_options"]["Hash"] = hash_mb
    config["engine"]["uci_options"]["Threads"] = threads
    config["engine"]["ponder"] = threads > 1
    book = book_path(bot_dir)
    polyglot = config["engine"]["polyglot"]
    polyglot["book"]["standard"] = [str(book)]
    polyglot["enabled"] = bool(polyglot["enabled"]) and book.is_file()
    syzygy = config["engine"]["lichess_bot_tbs"]["syzygy"]
    syzygy["paths"] = [str(bot_dir / "syzygy")]
    syzygy["enabled"] = bool(syzygy["enabled"]) and syzygy_count(bot_dir) == SYZYGY_FILES
    return config


def load_env(repo_root: Path) -> dict[str, str]:
    """Variables from `<repo_root>/.env`, overridden by the process environment."""
    env: dict[str, str] = {}
    dotenv = repo_root / ".env"
    if dotenv.is_file():
        for line in dotenv.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip().strip("\"'")
    env.update(os.environ)
    return env

"""Build the lichess-bot config and read secrets from the environment."""

import copy
import os
from pathlib import Path


def bot_threads(env: dict[str, str]) -> int:
    """`VEKTR_BOT_THREADS` as an int of at least 1; anything else means 1."""
    try:
        return max(1, int(env.get("VEKTR_BOT_THREADS", "1")))
    except ValueError:
        return 1


def render(
    template: dict, *, engine_dir: str, engine_name: str, hash_mb: int, threads: int = 1
) -> dict:
    """Fill the machine-specific values into a copy of the template.

    The token is never written here; the bridge reads it from LICHESS_BOT_TOKEN.
    """
    config = copy.deepcopy(template)
    config["engine"]["dir"] = engine_dir
    config["engine"]["name"] = engine_name
    config["engine"]["uci_options"]["Hash"] = hash_mb
    config["engine"]["uci_options"]["Threads"] = threads
    config["engine"]["ponder"] = threads > 1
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

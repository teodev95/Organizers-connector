"""organizers-connector: one inbox for all your task apps."""

__version__ = "0.1.0"

# Sent with every request: some services (e.g. Any.do behind Cloudflare)
# block the default "Python-urllib" user agent.
USER_AGENT = f"organizers-connector/{__version__} (+https://github.com/teodev95/organizers-connector)"


def default_env_path():
    """Where the local .env lives: the current folder if it has one, otherwise
    the project folder. This lets the MCP server, started by an AI client from
    any folder, find your tokens."""
    from pathlib import Path
    here = Path(".env")
    return here if here.exists() else Path(__file__).resolve().parent.parent / ".env"

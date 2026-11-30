"""organizers-connector: one inbox for all your task apps."""

__version__ = "0.1.0"

# Sent with every request: some services (e.g. Any.do behind Cloudflare)
# block the default "Python-urllib" user agent.
USER_AGENT = f"organizers-connector/{__version__} (+https://github.com/teodev95/organizers-connector)"

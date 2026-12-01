"""Connect to Orkes with the conductor-python SDK.

The SDK reads CONDUCTOR_SERVER_URL, CONDUCTOR_AUTH_KEY and CONDUCTOR_AUTH_SECRET from the environment.
When they are not set, they are loaded from the repo's .env file (real environment variables win).
"""
import os

from conductor.client.configuration.configuration import Configuration
from conductor.client.orkes_clients import OrkesClients

REPO_ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".env")


def _load_env(path=REPO_ENV):
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip().strip("'\""))
    except FileNotFoundError:
        pass


def clients():
    """OrkesClients: .get_workflow_client(), .get_metadata_client(), ..."""
    _load_env()
    return OrkesClients(Configuration())


def ui_url(path=""):
    """Orkes UI link, e.g. ui_url("/execution/<id>")."""
    _load_env()
    return os.environ["CONDUCTOR_SERVER_URL"].rstrip("/").removesuffix("/api") + path

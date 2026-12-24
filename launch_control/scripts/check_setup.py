"""Check the .env settings and that the Orkes key can do what the demo needs."""
import os
import sys

import _path  # noqa: F401
from app.orkes import OrkesError, client


def main() -> int:
    for var in ("CONDUCTOR_SERVER_URL", "CONDUCTOR_AUTH_KEY", "CONDUCTOR_AUTH_SECRET"):
        if not os.environ.get(var):
            print(f"  missing {var} in the repository .env")
            return 1
    if not os.environ["CONDUCTOR_SERVER_URL"].rstrip("/").endswith("/api"):
        print("  CONDUCTOR_SERVER_URL must end with /api")
        return 1
    o = client()
    try:
        version = o.call("GET", "/version", raw=True).strip('"')
        o.call("GET", "/metadata/taskdefs")
    except OrkesError as e:
        print(f"  Orkes refused the request: {e}")
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"  cannot reach {o.base}: {e}")
        return 1
    print(f"  connected to {o.ui_base} (Orkes {version})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

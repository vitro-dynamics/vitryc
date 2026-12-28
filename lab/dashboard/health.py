"""Compose readiness probe for the container's internal port."""

from urllib.request import urlopen


if __name__ == "__main__":
    with urlopen("http://127.0.0.1:8765/readyz", timeout=2) as response:
        if response.status != 200:
            raise SystemExit(1)

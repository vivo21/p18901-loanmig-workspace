from __future__ import annotations

import sys
import time
import urllib.request


def main() -> int:
    for url in sys.argv[1:]:
        deadline = time.time() + 90
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(url, timeout=2) as response:
                    if response.status == 200:
                        print(f"ready {url}")
                        break
            except Exception:
                time.sleep(0.5)
        else:
            print(f"not ready {url}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

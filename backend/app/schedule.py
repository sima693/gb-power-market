"""Run collection on a fixed interval.

The API stays read-only. This process is what keeps a deployment from going
stale: it collects immediately, then again every COLLECT_INTERVAL_SECONDS
(default 30 minutes). One failed run does not stop the loop.
"""

import logging
import os
import time

from app.collect import main as collect_main

logger = logging.getLogger("gbpower.schedule")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    interval = int(os.environ.get("COLLECT_INTERVAL_SECONDS", "1800"))
    regions = os.environ.get("COLLECT_REGIONS", "all")
    while True:
        started = time.monotonic()
        try:
            code = collect_main(["--source", "all", "--region", regions])
            if code != 0:
                logger.error("collection exited %s", code)
        except Exception:
            logger.exception("collection failed")
        remaining = interval - (time.monotonic() - started)
        if remaining > 0:
            time.sleep(remaining)


if __name__ == "__main__":
    main()

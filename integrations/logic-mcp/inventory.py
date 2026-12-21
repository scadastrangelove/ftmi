"""Generate a private snapshot or follow the selected Inspector strip on localhost."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from logicpad.report import create_server
from server import LOCK, inventory


def serve():
    httpd, url = create_server(inventory, LOCK)
    with httpd:
        print(url, flush=True)
        print("Read-only. Press Ctrl-C to stop.", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Serve a read-only, refreshable page on this Mac until Ctrl-C."
    )
    if parser.parse_args().live:
        serve()
    else:
        print(inventory.export()["html"])

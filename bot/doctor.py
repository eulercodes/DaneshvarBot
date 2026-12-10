"""Setup check: ``python -m bot.doctor <sheet link or id>``.

Verifies the service account can open the sheet and that the tabs and columns the
bot needs are present. Prints what is wrong in plain language.
"""

from __future__ import annotations

import sys

from .config import ConfigError, load_config
from .services import Services
from .sheets import TrackerError, extract_sheet_id
from .store import Store


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: python -m bot.doctor <google sheet link or id>")
        return 2
    sheet_id = extract_sheet_id(argv[1])
    if not sheet_id:
        print("That is not a Google Sheets link or id.")
        return 2
    try:
        config = load_config()
    except ConfigError as exc:
        print(f"Configuration problem: {exc}")
        return 1
    print(f"Service account: {config.service_account_email}")
    services = Services(config, Store(":memory:"))
    try:
        counts = services.connect_sync(0, sheet_id)
    except TrackerError as exc:
        print(f"FAIL: {exc}")
        return 1
    print("OK: sheet is readable and has the columns the bot needs.")
    for track, n in sorted(counts.items()):
        print(f"  {'Master' + chr(39) + 's' if track == 'M' else 'Doctorate'}: {n} professor(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

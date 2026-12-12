"""Live check: ``python -m bot.openalex_check "Author Name" "University"``.

Prints the candidates the bot would offer a moderator, using the real OpenAlex API. Handy for
verifying your network access and the OPENALEX_MAILTO setting.
"""

from __future__ import annotations

import asyncio
import os
import sys

from .openalex import OpenAlexClient, OpenAlexError, affiliation_matches


async def _run(name: str, university: str) -> int:
    client = OpenAlexClient(os.environ.get("OPENALEX_MAILTO") or None)
    try:
        authors = await client.search_authors(name, university)
        if not authors:
            print("No candidates.")
            return 1
        for i, a in enumerate(authors, 1):
            match = " [affiliation matches]" if affiliation_matches(a, university) else ""
            print(f"{i}. {a.name} ({a.id}){match}")
            print(
                f"   {', '.join(a.institutions) or 'no affiliation'} | h-index {a.h_index} | "
                f"{a.citations} citations | {a.works} works"
            )
        works = await client.top_works(authors[0].id, 3)
        print("\nTop papers of candidate 1:")
        for w in works:
            print(f"- {w.title} ({w.year}), {w.citations} citations")
        return 0
    except OpenAlexError as exc:
        print(f"FAIL: {exc}")
        return 1
    finally:
        await client.close()


def main() -> int:
    if len(sys.argv) < 2:
        print('Usage: python -m bot.openalex_check "Author Name" ["University"]')
        return 2
    return asyncio.run(_run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""))


if __name__ == "__main__":
    sys.exit(main())

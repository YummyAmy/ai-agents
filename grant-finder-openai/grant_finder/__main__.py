"""Command line: python -m grant_finder "We run after-school reading programs for kids in rural counties." """

import asyncio
import sys

from .agent import find_grants


def ask(keywords: list[str]) -> bool:
    answer = input(f"\nSearch Grants.gov for: {', '.join(keywords)}?  [y/n] ")
    return answer.strip().lower().startswith("y")


def main() -> None:
    profile = " ".join(sys.argv[1:]) or input("Describe your organization: ")
    out = asyncio.run(find_grants(profile, approve=ask))
    print(f"\nSearched: {', '.join(out['searched']) or 'nothing'}  ({out['total']} open listings found)")
    if out["guardrail"] == "tripped":
        print("The model named a grant that wasn't in the results, so here are the plain search results.")
    for g in out["results"]:
        print(f"\n{g['title']}\n  {g['agency']} · closes {g['closeDate'] or 'not set'}\n  {g['link']}")
        if g["why"]:
            print(f"  Why: {g['why']}")


if __name__ == "__main__":
    main()

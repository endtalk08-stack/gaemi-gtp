"""Retired one-off rerun: production stock analysis is scheduled only."""
import sys


def main():
    print("[rerun] disabled: stock analysis starts only at 00:30 KST", flush=True)
    return 2


if __name__ == "__main__":
    sys.exit(main())

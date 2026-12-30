#!/usr/bin/env python3
"""Evaluate macro event predictions with the local Qwen3.5-4B judge."""
import sys

from evalutaion import evaluation_main


if __name__ == "__main__":
    try:
        evaluation_main()
    except KeyboardInterrupt:
        print("\nPaused. Saved judgments can be resumed with --resume.", file=sys.stderr)
        sys.exit(130)
    except (ValueError, OSError, RuntimeError, ImportError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

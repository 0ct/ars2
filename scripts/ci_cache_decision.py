#!/usr/bin/env python3
import argparse
import shutil
from pathlib import Path


def decide(cache_hit, validation):
    if cache_hit not in {"true", "false"}:
        raise ValueError(f"invalid cache-hit state: {cache_hit!r}")
    if validation not in {"success", "failure", "skipped", "cancelled", ""}:
        raise ValueError(f"invalid cache-validation state: {validation!r}")
    required = cache_hit != "true" or validation != "success"
    if cache_hit != "true":
        reason = "cache miss"
    elif validation != "success":
        reason = f"cached validation {validation or 'missing'}"
    else:
        reason = "validated cache hit"
    return required, reason


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-hit", required=True)
    parser.add_argument("--validation", required=True)
    parser.add_argument("--github-output", type=Path)
    parser.add_argument("--github-summary", type=Path)
    args = parser.parse_args()

    required, reason = decide(args.cache_hit, args.validation)
    output = Path.cwd() / "output"
    if required and args.cache_hit == "true" and output.exists():
        try:
            shutil.rmtree(output)
        except OSError as error:
            raise SystemExit(f"failed to remove invalid cached output {output}: {error}") from error

    result = f"required={'true' if required else 'false'}"
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as stream:
            stream.write(result + "\n")
    if args.github_summary:
        message = f"Cached firmware validation was not successful ({args.validation or 'missing'}); rebuilding all firmware inputs." if required and args.cache_hit == "true" else f"Firmware full build required: {'true' if required else 'false'} ({reason})."
        with args.github_summary.open("a", encoding="utf-8") as stream:
            stream.write(message + "\n")
    print(result)


if __name__ == "__main__":
    main()

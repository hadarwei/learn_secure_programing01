#!/usr/bin/env python3
"""Build snippets/ from the per-station snippet.txt files and verify them.

A snippet.txt holds sections:   ### <output-name> <source-file>
Rules enforced (exit 1 on any violation):
  * every non-blank line, except '...', is an exact line of the source
    file, in the same order (so slides can never drift from the code)
  * no line longer than 70 characters
  * station snippets (s1..s4) have 15-25 lines; '...' counts as a line
Then writes snippets/<output-name>.txt and prints the slide table.
"""
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_WIDTH, MIN_LINES, MAX_LINES = 70, 15, 25

# Proposed slide numbers for the 90-minute deck (reassign to your deck).
SLIDES = {
    "s1-code": "4  Station 1 - the endpoint",
    "s1-fix": "6  Station 1 - the fix",
    "s2-code": "7  Station 2 - the search",
    "s2-fix": "9  Station 2 - the fix",
    "s3-code": "10 Station 3 - the chatbot",
    "s3-fix": "12 Station 3 - the fix",
    "s4-code-a": "13 Station 4 - the secret",
    "s4-code-b": "14 Station 4 - the error handler",
    "s4-fix": "15 Station 4 - the fix",
    "p1-deps": "16 Layer - dependencies",
    "p2-logging": "17 Layer - security logging",
}


def parse(path):
    sections, current = [], None
    for line in open(path).read().splitlines():
        if line.startswith("### "):
            _, name, source = line.split()
            current = (name, source, [])
            sections.append(current)
        elif current is not None:
            current[2].append(line.rstrip())
    return sections


def verify(name, source_path, lines):
    errors = []
    source = [l.rstrip() for l in open(source_path).read().splitlines()]
    pos = 0
    for number, line in enumerate(lines, 1):
        if len(line) > MAX_WIDTH:
            errors.append(f"{name}:{number} is {len(line)} chars: {line!r}")
        if not line.strip() or line.strip() == "...":
            continue
        try:
            pos = source.index(line, pos) + 1
        except ValueError:
            errors.append(f"{name}:{number} not in {source_path} "
                          f"(or out of order): {line!r}")
    if name[0] == "s" and not MIN_LINES <= len(lines) <= MAX_LINES:
        errors.append(f"{name} has {len(lines)} lines "
                      f"(need {MIN_LINES}-{MAX_LINES})")
    return errors


def main():
    os.makedirs(os.path.join(ROOT, "snippets"), exist_ok=True)
    files = glob.glob(os.path.join(ROOT, "**", "snippet.txt"),
                      recursive=True)
    rows, errors = [], []
    for path in sorted(files):
        for name, source, lines in parse(path):
            source_path = os.path.join(os.path.dirname(path), source)
            errors += verify(name, source_path, lines)
            out = os.path.join(ROOT, "snippets", name + ".txt")
            with open(out, "w") as f:
                f.write("\n".join(lines) + "\n")
            rows.append((name, len(lines)))
    order = list(SLIDES)
    rows.sort(key=lambda r: order.index(r[0]) if r[0] in order else 99)
    print("| Snippet file | Slide | Lines |")
    print("|---|---|---|")
    for name, count in rows:
        print(f"| `snippets/{name}.txt` | {SLIDES.get(name, '?')} "
              f"| {count} |")
    if errors:
        print("\nPROBLEMS:", *errors, sep="\n  ", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

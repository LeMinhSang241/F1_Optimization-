"""Static source audit only; does not compile TeX or claim page count."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re


def audit(root):
    root = Path(root).resolve()
    main = root / "main.tex"
    text = main.read_text(encoding="utf-8")
    sources = {"main.tex": text}
    missing = []
    for value in re.findall(r"\\(?:input|include)\{([^}]+)\}", text):
        path = (root / value).with_suffix(".tex")
        if not path.is_relative_to(root) or not path.is_file():
            missing.append(value)
        else:
            sources[path.relative_to(root).as_posix()] = path.read_text(encoding="utf-8")
    all_text = "\n".join(sources.values())
    bib_path = root / "refs.bib"
    bib = bib_path.read_text(encoding="utf-8")
    keys = re.findall(r"@\w+\s*\{\s*([^,\s]+)", bib)
    citations = {key.strip() for group in re.findall(r"\\cite\w*\*?(?:\[[^]]*\])*\{([^}]+)\}", all_text)
                 for key in group.split(",")}
    labels = re.findall(r"\\label\{([^}]+)\}", all_text)
    refs = set(re.findall(r"\\(?:ref|eqref|pageref|autoref)\{([^}]+)\}", all_text))
    graphics = []
    for value in re.findall(r"\\includegraphics(?:\[[^]]*\])?\{([^}]+)\}", all_text):
        p = root / value
        exists = p.is_file() if p.suffix else any(p.with_suffix(ext).is_file() for ext in (".pdf", ".png", ".jpg", ".eps"))
        graphics.append({"path": value, "exists": exists})
    undefined = sorted(refs - set(labels) - {"LastPage"})
    return {"scope": "Static source checks, not a TeX build or exact page estimate",
            "source_files": len(sources), "missing_inputs": missing,
            "missing_citation_keys": sorted(citations - set(keys)),
            "duplicate_bibliography_keys": [key for key, count in Counter(keys).items() if count > 1],
            "duplicate_labels": [key for key, count in Counter(labels).items() if count > 1],
            "undefined_static_refs": undefined, "graphics": graphics,
            "declared_documentclass": re.findall(r"\\documentclass(?:\[[^]]*\])?\{([^}]+)\}", text),
            "source_hashes": {name: hashlib.sha256(value.encode()).hexdigest() for name, value in sources.items()},
            "all_static_checks_pass": not missing and not (citations - set(keys)) and not undefined
                and len(labels) == len(set(labels)) and len(keys) == len(set(keys)) and all(g["exists"] for g in graphics),
            "limits": ["Does not resolve macros, bibliography authenticity or layout/overfull boxes",
                       "LastPage is provided by package at compile time",
                       "No compiler means page count and PDF output remain unverified"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print("Static report checks:", result["all_static_checks_pass"])
    if not result["all_static_checks_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

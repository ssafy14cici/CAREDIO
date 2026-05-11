"""Inject sha256 hashes from PyPI into a CycloneDX SBOM JSON in-place.

Selection priority per package version:
  1. manylinux*_x86_64 wheel (matches deployment target python:3.10-slim)
  2. py3-none-any wheel
  3. sdist
  4. first available file

Adds:
  - component.hashes: [{"alg": "SHA-256", "content": "..."}]
  - component.properties: [{"name": "caredio:sbom:hash_source_filename", "value": "..."}]

Usage:
  python scripts/inject_sbom_hashes.py docs/sbom-fastapi-api.cdx.json
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request


def pypi_release(name: str, version: str):
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    req = urllib.request.Request(url, headers={"User-Agent": "caredio-sbom-hasher/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(1 + attempt)
        except Exception:
            time.sleep(1 + attempt)
    return None


def pick_file(files):
    def rank(f):
        fn = f.get("filename", "")
        pt = f.get("packagetype", "")
        if "manylinux" in fn and "x86_64" in fn and "cp310" in fn:
            return 0
        if "manylinux" in fn and "x86_64" in fn:
            return 1
        if pt == "bdist_wheel" and "py3-none-any" in fn:
            return 2
        if pt == "sdist":
            return 3
        if pt == "bdist_wheel":
            return 4
        return 9

    return sorted(files, key=rank)[0] if files else None


def process(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        sbom = json.load(f)

    stats = {"total": 0, "hashed": 0, "missing": []}
    for comp in sbom.get("components", []):
        stats["total"] += 1
        name = comp.get("name")
        version = comp.get("version")
        if not name or not version:
            stats["missing"].append(f"{name}@{version}")
            continue
        # idempotent: skip if already hashed
        if comp.get("hashes"):
            stats["hashed"] += 1
            continue
        data = pypi_release(name, version)
        if not data:
            stats["missing"].append(f"{name}@{version}")
            continue
        f = pick_file(data.get("urls", []))
        if not f:
            stats["missing"].append(f"{name}@{version}")
            continue
        sha = f.get("digests", {}).get("sha256")
        if not sha:
            stats["missing"].append(f"{name}@{version}")
            continue
        comp["hashes"] = [{"alg": "SHA-256", "content": sha}]
        props = comp.setdefault("properties", [])
        props.append({"name": "caredio:sbom:hash_source_filename", "value": f.get("filename", "")})
        stats["hashed"] += 1

    with open(path, "w", encoding="utf-8") as f:
        json.dump(sbom, f, indent=2, ensure_ascii=False)

    return stats


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        s = process(arg)
        print(f"{arg}: hashed={s['hashed']}/{s['total']} missing={len(s['missing'])}")
        if s["missing"]:
            print("  missing:", ", ".join(s["missing"]))

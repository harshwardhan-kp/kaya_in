"""Download the public evaluation documents listed in data/manifest.json into evals/cache/.

Usage: python evals/fetch.py     (needs network; uses only the standard library)
Each file is checked against the SHA-256 recorded when the gold labels were written."""
import hashlib, json, pathlib, sys, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
CACHE = HERE / "cache"


def main():
    CACHE.mkdir(exist_ok=True)
    manifest = json.loads((HERE / "data" / "manifest.json").read_text())
    bad = 0
    for d in manifest["documents"]:
        dest = CACHE / d["file"]
        if not dest.exists():
            req = urllib.request.Request(d["url"], headers={"User-Agent": "Mozilla/5.0 (foreman-eval)"})
            try:
                dest.write_bytes(urllib.request.urlopen(req, timeout=60).read())
            except Exception as e:  # noqa: BLE001
                print(f"FAIL  {d['id']}: {e}")
                bad += 1
                continue
        h = hashlib.sha256(dest.read_bytes()).hexdigest()
        ok = h == d["sha256"]
        bad += 0 if ok else 1
        print(("ok    " if ok else "HASH MISMATCH  ") + d["id"])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

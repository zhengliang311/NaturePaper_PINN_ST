"""Download the existing CPU artifact subset on an Internet-connected server.

No installation, traffic computation, GPU allocation, or scientific admission.
The supplied metadata is selected from the repository's existing publisher records.
"""

import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import urllib.request


def main():
    records = json.loads(gzip.decompress(base64.b64decode(sys.argv[1])))
    root = Path(sys.argv[2]).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=False)
    (root / "artifacts.json").write_text(json.dumps(records, indent=2) + "\n")
    reuse = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else None
    started = time.monotonic()
    for record in records:
        if time.monotonic() - started > 600:
            raise TimeoutError("CPU bundle download budget exhausted")
        target = root / record["filename"]
        cached = reuse / record["filename"] if reuse is not None else None
        if cached is not None and cached.is_file() and cached.stat().st_size == record["size_bytes"]:
            with cached.open("rb") as source:
                old_digest = hashlib.file_digest(source, "sha256").hexdigest()
            if old_digest == record["sha256"]:
                shutil.copyfile(cached, target)
                print("REUSE_VERIFIED " + record["filename"], flush=True)
                continue
        digest = hashlib.sha256()
        size = 0
        print("DOWNLOAD " + record["filename"], flush=True)
        with urllib.request.urlopen(record["url"], timeout=60) as response:
            with target.open("xb") as output:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    size += len(block)
                    if size > record["size_bytes"]:
                        raise ValueError("download exceeds the existing publisher byte count")
                    output.write(block)
                    digest.update(block)
                    if time.monotonic() - started > 600:
                        raise TimeoutError("CPU bundle download budget exhausted")
        if size != record["size_bytes"] or digest.hexdigest() != record["sha256"]:
            raise ValueError("artifact differs from the existing publisher record")
    result = {
        "status": "DOWNLOAD_COMPLETE_NOT_INSTALLED",
        "host": os.uname().nodename,
        "artifact_count": len(records),
        "bytes": sum(item["size_bytes"] for item in records),
        "elapsed_seconds": time.monotonic() - started,
        "traffic_or_training_performed": False,
    }
    (root / "download-summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()

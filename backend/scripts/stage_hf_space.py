"""Assemble a Hugging Face Space folder: Dockerfile, app code and a built index.

The index is built here, on the dev machine, from the OCR cache with the same
settings the Space runs with (AITeamVN embedding, BM25 bigrams, OCR fix).

Run from ``backend/``:
  python scripts/stage_hf_space.py --out ../build/hf-space
Then upload ``--out`` to the Space (git push or ``huggingface-cli upload``).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
SPACE_FILES = BACKEND.parent / "deploy" / "hf-space"

# Must match the ENV block of deploy/hf-space/Dockerfile.
INDEX_ENV = {
    "EMBED_PROVIDER": "huggingface",
    "HF_EMBED_MODEL": "AITeamVN/Vietnamese_Embedding",
    "EMBED_WORD_SEGMENT": "false",
    "BM25_BIGRAMS": "true",
    "QDRANT_URL": "",
    "AUTO_INGEST": "false",
}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--source", default="18-vbhn-vpqh.pdf")
    args = p.parse_args()
    out: Path = args.out.resolve()

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    for name in ("Dockerfile", "README.md"):
        shutil.copy2(SPACE_FILES / name, out / name)
    shutil.copy2(BACKEND / "requirements.txt", out / "requirements.txt")
    shutil.copytree(BACKEND / "app", out / "app", ignore=shutil.ignore_patterns("__pycache__"))

    env = {
        **os.environ,
        **INDEX_ENV,
        "QDRANT_PATH": str(out / "storage" / "vector_db"),
        "BM25_INDEX_PATH": str(out / "storage" / "bm25_index"),
        "PYTHONIOENCODING": "utf-8",
    }
    subprocess.run(
        [sys.executable, str(BACKEND / "scripts" / "reindex_from_ocr.py"), "--source", args.source],
        cwd=BACKEND, env=env, check=True,
    )
    print(f"Space folder ready: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

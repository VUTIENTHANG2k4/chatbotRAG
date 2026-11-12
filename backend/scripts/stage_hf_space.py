"""Assemble a Hugging Face Space folder: Dockerfile, app code and a built index.

The index is built here, on the dev machine, from the OCR cache with the same
settings the Space runs with (AITeamVN embedding, BM25 bigrams, OCR fix).

Run from ``backend/``:
  python scripts/stage_hf_space.py --out ../build/hf-space [--sdk gradio]
Then upload ``--out`` to the Space (``hf upload <user>/<space> <out> . --repo-type space``).

--sdk docker (deploy/hf-space): Dockerfile with the model baked in; Docker
Spaces need a paid plan. --sdk gradio (deploy/hf-space-gradio): free CPU
basic; start.py runs the same FastAPI app, torch CPU comes from
requirements.txt and the model downloads on first start.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
SPACE_FILES = {
    "docker": (BACKEND.parent / "deploy" / "hf-space", ("Dockerfile", "README.md")),
    "gradio": (BACKEND.parent / "deploy" / "hf-space-gradio", ("start.py", "README.md")),
}
# Gradio Spaces install requirements.txt with pip: take torch from the CPU
# index (no CUDA wheels), pinned so pip cannot pick the PyPI build instead.
TORCH_CPU = "--extra-index-url https://download.pytorch.org/whl/cpu\ntorch==2.14.1+cpu\n\n"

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
    p.add_argument("--sdk", choices=sorted(SPACE_FILES), default="docker")
    args = p.parse_args()
    out: Path = args.out.resolve()

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    folder, names = SPACE_FILES[args.sdk]
    for name in names:
        shutil.copy2(folder / name, out / name)
    requirements = (BACKEND / "requirements.txt").read_text(encoding="utf-8")
    if args.sdk == "gradio":
        requirements = TORCH_CPU + requirements
    (out / "requirements.txt").write_text(requirements, encoding="utf-8")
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

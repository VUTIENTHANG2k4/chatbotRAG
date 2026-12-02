"""Export keepitreal/vietnamese-sbert to an 8-bit ONNX file for EMBED_PROVIDER=onnx.

Runs on the dev machine (needs torch + sentence-transformers + onnx + onnxruntime):
    pip install onnx onnxscript onnxruntime
    cd backend && python scripts/export_onnx_embedding.py [--out storage/models/vietnamese-sbert-onnx]

Quantization (why this recipe, measured 2026-12-02):
- quantize_dynamic on every MatMul quantizes activations too; the FFN output
  dense input (after GELU) has outliers, cosine vs fp32 drops to 0.70-0.95.
- MatMulNBits 8-bit is weight-only (activations stay fp32): cosine 0.9997.
  accuracy_level=4 runs int8 kernels: ~7x faster on one CPU thread.
- Word embeddings (~190 MB fp32) as int8 Gather: file 139 MB, cosine 0.997.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

TOKENIZER_FILES = ("vocab.txt", "bpe.codes", "added_tokens.json")


def export_fp32(model_name: str, out_dir: Path, fp32_path: Path) -> int:
    import torch
    from sentence_transformers import SentenceTransformer

    st = SentenceTransformer(model_name, device="cpu")
    transformer = st[0].auto_model.eval()
    tokenizer = st[0].tokenizer
    with tempfile.TemporaryDirectory() as tmp:
        tokenizer.save_pretrained(tmp)
        for name in TOKENIZER_FILES:
            if (Path(tmp) / name).exists():
                shutil.copy(Path(tmp) / name, out_dir / name)

    class LastHidden(torch.nn.Module):
        def __init__(self, model: torch.nn.Module) -> None:
            super().__init__()
            self.model = model

        def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
            return self.model(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state

    sample = tokenizer(["thời gian thử việc tối đa"], return_tensors="pt")
    axes = {0: "batch", 1: "seq"}
    torch.onnx.export(
        LastHidden(transformer),
        (sample["input_ids"], sample["attention_mask"]),
        str(fp32_path),
        input_names=["input_ids", "attention_mask"],
        output_names=["last_hidden_state"],
        dynamic_axes={"input_ids": axes, "attention_mask": axes, "last_hidden_state": axes},
        opset_version=17,
        dynamo=False,
    )
    return st.max_seq_length


def quantize(fp32_path: Path, out_path: Path) -> None:
    import onnx
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from onnxruntime.quantization.matmul_nbits_quantizer import (
        DefaultWeightOnlyQuantConfig,
        MatMulNBitsQuantizer,
    )

    cfg = DefaultWeightOnlyQuantConfig(block_size=32, is_symmetric=True, bits=8, accuracy_level=4)
    quantizer = MatMulNBitsQuantizer(onnx.load(str(fp32_path)), algo_config=cfg)
    quantizer.process()
    weight_only = fp32_path.with_name("model_w8.onnx")
    quantizer.model.save_model_to_file(str(weight_only), use_external_data_format=False)
    quantize_dynamic(str(weight_only), str(out_path), weight_type=QuantType.QInt8,
                     op_types_to_quantize=["Gather"])


def verify(model_name: str, out_dir: Path, model_file: str) -> float:
    import numpy as np
    from sentence_transformers import SentenceTransformer

    from app.services.embeddings import OnnxSbertEmbeddings

    texts = [
        "Thời gian thử việc tối đa là bao lâu?",
        "Điều 25. Thời gian thử việc\nThời gian thử việc do hai bên thỏa thuận căn cứ vào tính chất "
        "và mức độ phức tạp của công việc nhưng chỉ được thử việc một lần đối với một công việc.",
        "nghi viec phai bao truoc may ngay",
        "Người sử dụng lao động không được xử lý kỷ luật lao động bằng hình thức phạt tiền, cắt lương.",
    ]
    ref = SentenceTransformer(model_name, device="cpu").encode(texts, normalize_embeddings=True)
    got = np.array(OnnxSbertEmbeddings(out_dir, model_file, threads=2).embed_documents(texts))
    return float((ref * got).sum(axis=1).min())


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--model", default="keepitreal/vietnamese-sbert")
    p.add_argument("--out", type=Path, default=BACKEND / "storage" / "models" / "vietnamese-sbert-onnx")
    p.add_argument("--file", default="model_q8.onnx")
    p.add_argument("--min-cosine", type=float, default=0.98)
    args = p.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        fp32 = Path(tmp) / "model.onnx"
        max_len = export_fp32(args.model, args.out, fp32)
        if max_len != 256:
            raise SystemExit(f"max_seq_length={max_len}; PhobertBPE assumes 256")
        quantize(fp32, args.out / args.file)

    size_mb = (args.out / args.file).stat().st_size / 2**20
    cos = verify(args.model, args.out, args.file)
    print(f"{args.out / args.file}: {size_mb:.0f} MB, min cosine vs sentence-transformers {cos:.4f}")
    if cos < args.min_cosine:
        raise SystemExit(f"cosine {cos:.4f} < {args.min_cosine}: do not use this file")


if __name__ == "__main__":
    main()

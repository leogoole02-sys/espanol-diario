#!/usr/bin/env python3
"""Convert a NeMo-exported encoder to self-contained per-column QUInt8 ONNX.

Only quantize constant MatMul weights, as in the upstream Sherpa exporter.
Read one tensor at a time to avoid materializing the 2.4 GiB FP32 encoder.
Input files come from the pinned Sherpa exporter before its quantization stage.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, compose, helper, numpy_helper
from onnx.external_data_helper import load_external_data_for_model
from onnxruntime.quantization.quant_utils import quantize_data


def quantize_weight(tensor, directory, prefix):
    source = numpy_helper.to_array(tensor, base_dir=str(directory))
    rows, columns = source.shape
    weights = np.empty((rows, columns), dtype=np.uint8)
    zeros = np.empty(columns, dtype=np.uint8)
    scales = np.empty(columns, dtype=np.float32)
    for col in range(columns):
        zeros[col], scales[col], weights[:, col] = quantize_data(
            source[:, col], TensorProto.UINT8, symmetric=False
        )
    return [numpy_helper.from_array(value, f"{prefix}_{suffix}")
            for suffix, value in (("weight", weights), ("zero", zeros), ("scale", scales))]


def quantize_encoder(path):
    model = onnx.load(path, load_external_data=False)
    weights = {t.name: t for t in model.graph.initializer}
    converted = {}
    nodes = []
    for index, old in enumerate(model.graph.node):
        w = weights.get(old.input[1]) if old.op_type == "MatMul" else None
        if w is None or w.data_type != TensorProto.FLOAT or len(w.dims) != 2:
            nodes.append(old)
            continue
        prefix = f"tralive_quant_{index}"
        if w.name not in converted:
            converted[w.name] = quantize_weight(w, path.parent, prefix)
        weight, zero, scale = [t.name for t in converted[w.name]]
        qx, xs, xz, product, cast, product_scale = (
            f"{prefix}_{label}" for label in ("x", "xs", "xz", "product", "cast", "scales")
        )
        nodes.extend((
            helper.make_node("DynamicQuantizeLinear", [old.input[0]], [qx, xs, xz]),
            helper.make_node("MatMulInteger", [qx, weight, xz, zero], [product]),
            helper.make_node("Cast", [product], [cast], to=TensorProto.FLOAT),
            helper.make_node("Mul", [xs, scale], [product_scale]),
            helper.make_node("Mul", [cast, product_scale], list(old.output)),
        ))
    assert len(converted) >= 100, f"Expected at least 100 linear weights, got {len(converted)}"
    used = {name for node in nodes for name in node.input}
    keep = [w for w in weights.values() if w.name not in converted or w.name in used]
    del model.graph.initializer[:]
    model.graph.initializer.extend(keep)
    for packed in converted.values():
        model.graph.initializer.extend(packed)
    del model.graph.node[:]
    model.graph.node.extend(nodes)
    load_external_data_for_model(model, str(path.parent))
    return model


def attach_prompt(encoder, prompt_path, metadata):
    prompt = onnx.load(prompt_path)
    opsets = {}
    for model in (encoder, prompt):
        for opset in model.opset_import:
            opsets[opset.domain] = max(opsets.get(opset.domain, 0), opset.version)
    for model in (encoder, prompt):
        del model.opset_import[:]
        model.opset_import.extend(helper.make_opsetid(k, v) for k, v in opsets.items())
    prompt.ir_version = encoder.ir_version
    prompt = compose.add_prefix(prompt, "prompt_")
    for node in prompt.graph.node:
        for index, name in enumerate(node.input):
            if name == "prompt_prompt_index":
                node.input[index] = "prompt_index"
    prompt.graph.input[1].name = "prompt_index"
    encoded, lengths = [value.name for value in encoder.graph.output]
    merged = compose.merge_models(encoder, prompt, io_map=[(encoded, "prompt_encoded")],
                                  outputs=["prompt_output", lengths])
    values = {value.name: value for value in merged.graph.output}
    del merged.graph.output[:]
    merged.graph.output.extend((values["prompt_output"], values[lengths]))
    helper.set_model_props(merged, {key: str(value) for key, value in metadata.items()})
    return merged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    root = parser.parse_args().directory
    metadata = json.loads((root / "model-metadata.json").read_text())
    assert json.loads(metadata["prompt_dictionary"])["es"] == 3
    encoder = attach_prompt(quantize_encoder(root / "encoder.raw.onnx"), root / "prompt.onnx", metadata)
    encoder_path = root / "encoder.int8.onnx"
    onnx.save(encoder, encoder_path)
    del encoder
    decoder_path = root / "decoder.onnx"
    decoder = onnx.load(decoder_path)
    helper.set_model_props(decoder, {"streaming_model_type": "nemo_parakeet_unified_streaming"})
    onnx.save(decoder, decoder_path)
    for path in (encoder_path, decoder_path, root / "joiner.onnx"):
        onnx.checker.check_model(path)
    print(f"Checked Spanish-prompt encoder, decoder and joiner ({encoder_path.stat().st_size:,} encoder bytes).")


if __name__ == "__main__":
    main()

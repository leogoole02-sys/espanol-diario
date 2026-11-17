#!/usr/bin/env python3
"""Run the pinned upstream export through the acoustic and prompt graph stage."""
import argparse
import gc
import json
from pathlib import Path
import sys

import torch
from nemo.core.connectors.save_restore_connector import SaveRestoreConnector


def load_mapped(weights, map_location="cpu"):
    return torch.load(weights, map_location=map_location, mmap=True, weights_only=True)


def assign_weights(self, instance, state_dict, strict):
    instance.load_state_dict(state_dict, strict=strict, assign=True)
    instance._set_model_restore_state(is_being_restored=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream_exporter", type=Path)
    parser.add_argument("checkpoint", type=Path)
    args = parser.parse_args()
    source = args.upstream_exporter.read_text(encoding="utf-8")
    start = source.index('    raw_encoder = onnx.load("encoder.raw.onnx")')
    end = source.index('    encoder_dim = ', start)
    source = source[:start] + '''    model.decoder.export("decoder.onnx")
    model.joint.export("joiner.onnx")
''' + source[end:]
    start = source.index('    merge_prompt("encoder.raw.onnx"')
    end = source.index('\n\nif __name__ == "__main__":', start)
    source = source[:start] + '''    del model
    gc.collect()
    Path("model-metadata.json").write_text(json.dumps(metadata), encoding="utf-8")

''' + source[end:]
    SaveRestoreConnector._load_state_dict_from_disk = staticmethod(load_mapped)
    SaveRestoreConnector.load_instance_with_state_dict = assign_weights
    sys.argv = [str(args.upstream_exporter), "--model", str(args.checkpoint.resolve()), "--left-context", "37"]
    exec(compile(source, str(args.upstream_exporter), "exec"),
         {"__name__": "__main__", "__file__": str(args.upstream_exporter), "gc": gc, "json": json})


if __name__ == "__main__":
    main()

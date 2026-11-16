#!/usr/bin/env python3
"""Exercise RTranslator's pinned MADLAD int4 ONNX pack, outside the Android runtime."""
import argparse
from pathlib import Path
import re
import resource
import time

import numpy as np
import onnxruntime as ort
import sentencepiece as spm
from tokenizers import Tokenizer


def find_asset(root, filename, folder=None):
    matches = [p for p in root.rglob(filename) if folder is None or folder in p.parts]
    if len(matches) != 1:
        raise ValueError(f"Expected one {filename} in {folder or root}, found {len(matches)}")
    return matches[0]


def open_session(path):
    config = ort.SessionOptions()
    config.intra_op_num_threads = 2
    config.inter_op_num_threads = 1
    config.enable_cpu_mem_arena = False
    config.enable_mem_pattern = False
    return ort.InferenceSession(str(path), sess_options=config, providers=["CPUExecutionProvider"])


class Madlad:
    def __init__(self, root):
        self.tokenizer = spm.SentencePieceProcessor(model_file=str(find_asset(root, "spiece.model")))
        self.encoder = open_session(find_asset(root, "madlad_encoder_4bit.onnx", "Int4Acc4"))
        self.decoder = open_session(find_asset(root, "madlad_decoder_4bit.onnx", "Int4Acc4"))
        self.embed = open_session(find_asset(root, "madlad_embed_8bit.onnx"))
        self.init_cache = open_session(find_asset(root, "madlad_cache_initializer_4bit.onnx", "Int4Acc4"))
        self.decoder_fields = {item.name: item for item in self.decoder.get_inputs()}
        self.cache_keys = [name for name in self.decoder_fields if name.startswith("past_key_values.")]
        if not self.cache_keys:
            raise ValueError("Expected a cached MADLAD decoder")

    @staticmethod
    def mask_for(session, name, mask):
        dtype = next(item.type for item in session.get_inputs() if item.name == name)
        return mask.astype(np.int32 if dtype == "tensor(int32)" else np.int64, copy=False)

    def translate(self, source, limit=80):
        eos = self.tokenizer.eos_id()
        prefix = self.tokenizer.encode("<2zh> " + source) + [eos]
        tokens = np.asarray([prefix], dtype=np.int64)
        mask = np.ones_like(tokens)
        embed = self.embed.run(["embed_matrix"], {"input_ids": tokens})[0]
        hidden = self.encoder.run(["last_hidden_state"], {
            "input_ids": tokens,
            "attention_mask": self.mask_for(self.encoder, "attention_mask", mask),
            "embed_matrix": embed,
        })[0]
        fixed_names = [name.replace("past_key_values.", "present.", 1) for name in self.cache_keys if ".encoder." in name]
        fixed = dict(zip(fixed_names, self.init_cache.run(fixed_names, {"encoder_hidden_states": hidden})))
        del hidden, embed
        growing_keys = [name for name in self.cache_keys if ".decoder." in name]
        growing_names = [name.replace("past_key_values.", "present.", 1) for name in growing_keys]
        cache = {}
        for name in growing_keys:
            field = self.decoder_fields[name]
            dtype = np.float16 if field.type == "tensor(float16)" else np.float32
            cache[name] = np.empty((1, 16, 0, 128), dtype=dtype)
        fixed_inputs = {name.replace("present.", "past_key_values.", 1): data for name, data in fixed.items()}
        tail = 0
        result = []
        for _ in range(limit):
            token = np.asarray([[tail]], dtype=np.int64)
            embedding = self.embed.run(["embed_matrix"], {"input_ids": token})[0]
            feeds = {
                "input_ids": token,
                "embed_matrix": embedding,
                "encoder_attention_mask": self.mask_for(self.decoder, "encoder_attention_mask", mask),
                **fixed_inputs,
                **cache,
            }
            logits, *states = self.decoder.run(["logits", *growing_names], feeds)
            tail = int(logits[0, -1].argmax())
            if tail == eos:
                break
            result.append(tail)
            cache = dict(zip(growing_keys, states))
        return self.tokenizer.decode(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("--tokenizer-json", type=Path)
    args = parser.parse_args()
    started = time.perf_counter()
    engine = Madlad(args.pack)
    if args.tokenizer_json:
        portable = Tokenizer.from_file(str(args.tokenizer_json))
        for example in ("La clase empieza a las cuatro de la tarde.", "El turismo de negocios incluye ferias y congresos.", "¿Qué significa ‘exposición’?", "Señor, ¿qué ocurrió en el congreso?"):
            prompt = "<2zh> " + example
            native_tokens = engine.tokenizer.encode(prompt)
            portable_tokens = portable.encode(prompt, add_special_tokens=False).ids
            if portable_tokens != native_tokens:
                raise ValueError(f"Tokenizer parity mismatch for {prompt!r}: {native_tokens} != {portable_tokens}")
        print("Portable MADLAD tokenizer matches the SentencePiece pack on four Spanish inputs", flush=True)
    print(f"Loaded exact MADLAD pack in {time.perf_counter() - started:.2f} s", flush=True)
    for text in ("La clase empieza a las cuatro de la tarde.", "El turismo de negocios incluye ferias y congresos."):
        started = time.perf_counter()
        translated = engine.translate(text)
        print(f"{text}\n{translated}\nDuration: {time.perf_counter() - started:.2f} s", flush=True)
        if len(re.findall("[\u3400-\u9fff]", translated)) < 2:
            raise ValueError("MADLAD failed to produce Chinese text")
    print(f"Host peak RSS: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MiB")


if __name__ == "__main__":
    main()

# Tralive Nemotron trial

The Android package `app.tralive.nemotron` installs alongside the earlier Tralive editions. In 模型管理, import the separate ZIP under Nemotron 西语 INT8 and tap 使用. The portable model importer verifies each SHA-256 before moving the staged files into the app's model directory. Only import the separate model ZIP from the matching trial.

Nemotron is optional and uses the same 16 kHz PCM input as Kroko. The app keeps decoder state across subtitle boundaries and consumes the final audio tail on pause and stop. The trial ships Android ARM64 and x86_64 libraries. The model weights are separate from the APK.

## Reproduce the model ZIP

- NVIDIA checkpoint revision `023ce907267a09a308a5cb69239447cb3d0c1597` from `nvidia/nemotron-labs-unified-asr-0.6b`.
- Sherpa source commit `da171455cc21e88980fd8a3d6c7d2de3d0eb46df` from `JulianPscheid/sherpa-onnx`.
- NeMo Speech commit `67ecdc083a8d3cd09172f35e2bb5c2a049b2f506` with its ASR dependencies, PyTorch CPU, ONNX and ONNX Runtime.

Run the following commands in a directory with room for the intermediate weights. Use a disk-backed temporary directory while restoring and exporting the checkpoint.

```sh
python /path/to/espanol-diario/scripts/export_nemotron_raw.py /path/to/sherpa-onnx/scripts/nemo/nemotron-labs-unified-asr-0.6b/export_onnx.py /path/to/checkpoint.nemo
python /path/to/espanol-diario/scripts/quantize_nemotron_encoder.py .
python /path/to/espanol-diario/scripts/package_nemotron_model.py . /path/to/nvidia-notices Tralive-Nemotron-ES-INT8-Model.zip
```

The notices directory carries `LICENSE.md`, `README.md`, `bias.md`, `explainability.md`, `privacy.md` and `safety.md` from the pinned NVIDIA checkpoint revision. The ONNX export uses the 2.96 s history, 0.56 s chunk and 0.56 s look-ahead configuration.

# The handwriting model

`handwriting-1.pack` is what Ink Notebook downloads once for handwriting recognition on the device. It is 11.4 MB, and the plugin only uses it if its SHA-256 is the one in [`src/core/handwriting/pack.ts`](../src/core/handwriting/pack.ts).

| In the pack | From | License | Changed |
| --- | --- | --- | --- |
| `model.onnx` | [PP-OCRv6 small, text recognition](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx) by the PaddlePaddle authors ([PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)) | [Apache 2.0](LICENSE-paddleocr.txt) | The last layer is reduced from 18,710 to 352 outputs (the characters of European languages and some symbols), and the weights are stored with 16 bits |
| `ort.wasm` | [ONNX Runtime Web](https://github.com/microsoft/onnxruntime) 1.31.1 by Microsoft | [MIT](LICENSE-onnxruntime.txt) | – |
| `words/en`, `de`, `fr`, `es`, `it`, `nl`, `pt` | [FrequencyWords](https://github.com/hermitdave/FrequencyWords) by Hermit Dave, made from OpenSubtitles 2018 | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Of each 50,000-word list, only the entries made of letters and apostrophes; the lists stay under CC BY-SA 4.0 |

Nothing in it was trained for Ink Notebook, and no handwriting of users is in it.

## Build it

```bash
python3 -m venv venv && venv/bin/pip install onnx numpy pyyaml
venv/bin/python models/build-pack.py
```

Every source is pinned by its SHA-256 in `sources.sha256.json`. Two runs gave the same file, bit for bit. How to publish a new version: [`docs/development.md`](../docs/development.md#the-handwriting-model).

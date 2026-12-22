#!/usr/bin/env python3
"""Builds models/handwriting-<n>.pack, what on-device handwriting recognition downloads once.

    python3 -m venv venv && venv/bin/pip install onnx numpy pyyaml
    venv/bin/python models/build-pack.py

The pack is gzip of: "INKPACK1", the length of a JSON header (uint32, little endian), the
header {"version", "chars", "files": {name: [offset, length]}}, and the files:
  model.onnx   PP-OCRv6 small (PaddleOCR), reduced to the characters of European languages, 16-bit weights
  ort.wasm     ONNX Runtime Web (must be the version in package.json)
  words/<l>    the most frequent words of a language with their counts
Sources, licences and what was changed: models/README.md. Every download is pinned by its SHA-256.
"""
import gzip, hashlib, io, json, struct, sys, urllib.request
from pathlib import Path

import numpy as np
import onnx
import yaml
from onnx import TensorProto, helper, numpy_helper

VERSION = 1
HERE = Path(__file__).resolve().parent
MODEL = "https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx/resolve/b8f84f0b80c529de40b4fbb3544b84fa7233a513/"
ORT = json.loads((HERE.parent / "package.json").read_text())["devDependencies"]["onnxruntime-web"]
WORDS = "https://raw.githubusercontent.com/hermitdave/FrequencyWords/525f9b560de45753a5ea01069454e72e9aa541c6/content/2018/{0}/{0}_50k.txt"
LANGUAGES = ["en", "de", "fr", "es", "it", "nl", "pt"]
SYMBOLS = "–—‘’“”„…•€→←↑↓⇒×÷≈≠≤≥±°√∞∑∆αβγδλμπσω□☐☑✓"
PINS = HERE / "sources.sha256.json"

pins = json.loads(PINS.read_text()) if PINS.exists() else {}


def fetch(url: str) -> bytes:
    data = urllib.request.urlopen(url).read()
    digest = hashlib.sha256(data).hexdigest()
    if "--pin" in sys.argv:
        pins[url] = digest
    elif pins.get(url) != digest:
        sys.exit(f"{url}: SHA-256 {digest} is not the pinned one ({pins.get(url)})")
    return data


def european(c: str) -> bool:
    return len(c) == 1 and ((0x20 <= ord(c) < 0x180 and not 0x7F <= ord(c) < 0xA1) or c in SYMBOLS)


def model() -> tuple[bytes, list[str]]:
    net = onnx.load_from_string(fetch(MODEL + "inference.onnx"))
    dictionary = yaml.safe_load(fetch(MODEL + "inference.yml"))["PostProcess"]["character_dict"]
    classes, chars = [0], [""]  # 0: none (CTC blank)
    for i, c in [*enumerate(dictionary, 1), (len(dictionary) + 1, " ")]:
        if european(c) and c not in chars:
            classes.append(i)
            chars.append(c)
    # the last layer has a column per character: keep those of the characters
    for t in net.graph.initializer:
        if t.name in ("linear_8.w_0", "linear_8.b_0"):
            t.CopyFrom(numpy_helper.from_array(numpy_helper.to_array(t)[..., classes], t.name))
    net.graph.output[0].type.tensor_type.shape.dim[2].dim_value = len(classes)
    del net.graph.value_info[:]
    # 16-bit weights (half the download), turned back into 32-bit ones when the model is loaded
    casts = []
    for t in net.graph.initializer:
        a = numpy_helper.to_array(t)
        if a.dtype == np.float32 and a.size > 64:
            name = t.name
            t.CopyFrom(numpy_helper.from_array(a.astype(np.float16), name + "_16"))
            casts.append(helper.make_node("Cast", [name + "_16"], [name], to=TensorProto.FLOAT))
    for k, c in enumerate(casts):
        net.graph.node.insert(k, c)
    onnx.checker.check_model(net)
    return net.SerializeToString(), chars


def words(lang: str) -> bytes:
    out = []
    for line in fetch(WORDS.format(lang)).decode("utf-8").splitlines():
        w, n = line.rsplit(" ", 1)
        if all(c.isalpha() or c in "'’" for c in w) and any(c.isalpha() for c in w):
            out.append(f"{w} {n}")
    return "\n".join(out).encode("utf-8")


net, chars = model()
files = {"model.onnx": net, "ort.wasm": fetch(f"https://cdn.jsdelivr.net/npm/onnxruntime-web@{ORT}/dist/ort-wasm-simd-threaded.wasm")}
for lang in LANGUAGES:
    files[f"words/{lang}"] = words(lang)
index, body = {}, io.BytesIO()
for name, data in files.items():
    body.write(b"\0" * (-body.tell() % 16))
    index[name] = [body.tell(), len(data)]
    body.write(data)
header = json.dumps({"version": VERSION, "chars": chars, "files": index}, ensure_ascii=False).encode("utf-8")
raw = b"INKPACK1" + struct.pack("<I", len(header)) + header + body.getvalue()
pack = gzip.compress(raw, 9, mtime=0)
(HERE / f"handwriting-{VERSION}.pack").write_bytes(pack)
if "--pin" in sys.argv:
    PINS.write_text(json.dumps(pins, indent=2) + "\n")
print(f"handwriting-{VERSION}.pack  {len(pack)} bytes  sha256 {hashlib.sha256(pack).hexdigest()}")

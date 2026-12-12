"""Builds the folder of a model of word vectors for GroupDocs.Search from the files of a static embedding model of
Hugging Face (sentence-transformers StaticEmbedding): a table with a vector for every token of the vocabulary.

Usage:
    pip install numpy
    python build_word_vectors_package.py [--model FOLDER] [--output FOLDER] [--dimension N]
                                         [--id ID] [--version VERSION] [--license LICENSE] [--source URL]

By default the model is taken from "hf/static-similarity-mrl-multilingual-v1" next to the script, and the folder
"packages/static-similarity-mrl-multilingual-v1" is written; the folder of an earlier build is replaced. The vectors
of the model are trained so that their first components are vectors by themselves (Matryoshka), and --dimension tells
how many of them are taken: 512 by default, which gives about 99% of the quality of the whole vectors with a file of
half the size.

The folder of a model has:
    model.json          the description of the model: the tokenizer, the vectors, the files with sizes and checksums
    vocab.txt           the vocabulary: a token per line, in the order of the identifiers
    vectors.bin         the vectors of the tokens: a scale and a byte for a component, see below
    NOTICE.txt          the origin of the model, its license and the changes made
and the license files of the model, if the model of Hugging Face has them.

The file of the vectors:
    4 bytes             the tag "GDWV"
    1 byte              the version of the format, 1
    3 bytes             zeros
    int32               the number of the tokens, little-endian
    int32               the number of the components of a vector, little-endian
    float32 x tokens    the scales of the vectors of the tokens, little-endian
    int8 x tokens x components
                        the components of the vectors of the tokens
The vector of a token is its components multiplied by its scale. The vector of a text is the mean of the vectors
of its tokens.

The script checks the result: it reads the folder back and compares the vectors of the file with the vectors of
the model. If the package "tokenizers" is installed, it also prints the similarities of sample texts.
"""
import argparse
import hashlib
import json
import os
import shutil
import struct
import sys
import time

import numpy as np

from build_model_package import prepare_output_folder

FORMAT = 1
VECTORS_VERSION = 1
DEFAULT_NAME = "static-similarity-mrl-multilingual-v1"
DEFAULT_SOURCE = "https://huggingface.co/sentence-transformers/" + DEFAULT_NAME
DEFAULT_DIMENSION = 512
MAX_DIMENSION = 8192
LICENSE_FILES = ("LICENSE", "LICENSE.txt", "LICENSE.md", "NOTICE", "NOTICE.txt", "NOTICE.md")
TENSOR_NAMES = ("embedding.weight", "embeddings", "embedding")

# Texts of the same meaning in different languages, and texts of other meanings
SAMPLES = [
    ("The tenant may terminate the lease early.", "The lease agreement can be ended ahead of time by the renter."),
    ("The tenant may terminate the lease early.", "Арендатор вправе досрочно расторгнуть договор аренды."),
    ("The tenant may terminate the lease early.", "Der Mieter kann den Mietvertrag vorzeitig kündigen."),
    ("The tenant may terminate the lease early.", "Whisk the eggs with sugar and bake the sponge."),
    ("Payment is due within thirty days of the invoice.", "Оплата производится в течение тридцати дней."),
    ("Payment is due within thirty days of the invoice.", "Heavy rain is expected along the coast on Saturday."),
]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def find_file(model_folder, name):
    """A file of the model: next to the description of the modules or in the folder of the module."""
    candidates = [os.path.join(model_folder, name)]
    modules = os.path.join(model_folder, "modules.json")
    if os.path.exists(modules):
        for module in read_json(modules):
            candidates.append(os.path.join(model_folder, module.get("path", ""), name))
    candidates.append(os.path.join(model_folder, "0_StaticEmbedding", name))
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    raise SystemExit("The file %s is not found in the folder of the model: %s" % (name, model_folder))


def read_tokenizer(path):
    """The settings of the tokenizer and the tokens in the order of the identifiers."""
    description = read_json(path)
    model = description["model"]
    if model.get("type") != "WordPiece":
        raise SystemExit("The tokenizer of the model is %s, and WordPiece is required." % model.get("type"))
    normalizer = description.get("normalizer") or {}
    if normalizer.get("type") != "BertNormalizer":
        raise SystemExit("The normalizer of the model is %s, and BertNormalizer is required." % normalizer.get("type"))
    if (description.get("pre_tokenizer") or {}).get("type") != "BertPreTokenizer":
        raise SystemExit("The pre-tokenizer of the model is not BertPreTokenizer.")

    vocabulary = model["vocab"]
    tokens = [None] * len(vocabulary)
    for token, token_id in vocabulary.items():
        if not 0 <= token_id < len(tokens) or tokens[token_id] is not None:
            raise SystemExit("The identifiers of the tokens of the vocabulary are not the numbers from 0 in a row.")
        tokens[token_id] = token

    lowercase = bool(normalizer.get("lowercase", True))
    strip_accents = normalizer.get("strip_accents")
    settings = {
        "type": "WordPiece",
        "vocabulary": "vocab.txt",
        "cleanText": bool(normalizer.get("clean_text", True)),
        "handleChineseChars": bool(normalizer.get("handle_chinese_chars", True)),
        "stripAccents": lowercase if strip_accents is None else bool(strip_accents),
        "lowercase": lowercase,
        "unknownToken": model.get("unk_token", "[UNK]"),
        "continuingSubwordPrefix": model.get("continuing_subword_prefix", "##"),
        "maxInputCharsPerWord": int(model.get("max_input_chars_per_word", 100)),
    }
    return settings, tokens


def open_vectors(path):
    """The table of the vectors of the tokens of a file of the safetensors format, without reading it as a whole."""
    with open(path, "rb") as f:
        header_length = struct.unpack("<Q", f.read(8))[0]
        if not 2 <= header_length <= 100 << 20:
            raise SystemExit("The file %s is not a file of the safetensors format." % path)
        header = json.loads(f.read(header_length).decode("utf-8"))
    tensors = {name: item for name, item in header.items() if name != "__metadata__"}
    name = next((name for name in TENSOR_NAMES if name in tensors), None)
    if name is None:
        tables = [name for name, item in tensors.items() if len(item.get("shape", [])) == 2]
        if len(tables) != 1:
            raise SystemExit("The file %s has no single table of vectors: its tensors are %s." % (
                path, ", ".join(sorted(tensors))))
        name = tables[0]
    item = tensors[name]
    types = {"F32": np.dtype("<f4"), "F16": np.dtype("<f2"), "F64": np.dtype("<f8")}
    if item["dtype"] not in types or len(item["shape"]) != 2:
        raise SystemExit("The tensor %s of the file %s is not a table of numbers: %s %s." % (
            name, path, item["dtype"], item["shape"]))
    start, end = item["data_offsets"]
    table = np.memmap(path, dtype=types[item["dtype"]], mode="r", offset=8 + header_length + start,
                      shape=tuple(item["shape"]))
    if end - start != table.nbytes:
        raise SystemExit("The tensor %s of the file %s does not fit its place." % (name, path))
    return name, table


def quantize(table, dimension):
    """A scale and a byte for a component for every vector: the vector is the bytes multiplied by the scale."""
    count = table.shape[0]
    scales = np.zeros(count, dtype=np.float32)
    components = np.zeros((count, dimension), dtype=np.int8)
    for start in range(0, count, 8192):
        rows = np.asarray(table[start:start + 8192, :dimension], dtype=np.float64)
        if not np.isfinite(rows).all():
            raise SystemExit("The table of the vectors has a value that is not a finite number.")
        peak = np.abs(rows).max(axis=1)
        scale = (peak / 127).astype(np.float32)
        # The scale of single precision is the one that is written: the bytes are rounded for it
        divisor = np.where(scale > 0, scale.astype(np.float64), 1.0)
        scaled = rows / divisor[:, None]
        rounded = np.sign(scaled) * np.floor(np.abs(scaled) + 0.5)
        components[start:start + len(rows)] = np.clip(rounded, -127, 127).astype(np.int8)
        scales[start:start + len(rows)] = scale
    return scales, components


def write_vectors(path, scales, components):
    with open(path, "wb") as f:
        f.write(b"GDWV")
        f.write(bytes([VECTORS_VERSION, 0, 0, 0]))
        f.write(struct.pack("<ii", components.shape[0], components.shape[1]))
        f.write(scales.astype("<f4").tobytes())
        f.write(components.tobytes())


def read_vectors(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"GDWV" or data[4] != VECTORS_VERSION or data[5:8] != b"\0\0\0":
        raise SystemExit("CHECK FAILED: the header of the file of the vectors is not read back.")
    count, dimension = struct.unpack("<ii", data[8:16])
    if len(data) != 16 + count * 4 + count * dimension:
        raise SystemExit("CHECK FAILED: the length of the file of the vectors does not fit its header.")
    scales = np.frombuffer(data, dtype="<f4", count=count, offset=16)
    components = np.frombuffer(data, dtype=np.int8, count=count * dimension, offset=16 + count * 4)
    return scales, components.reshape(count, dimension)


def notice(arguments, source_dimension):
    changes = []
    if arguments.dimension < source_dimension:
        changes.append("- the first %d of the %d components of every vector were taken;" % (
            arguments.dimension, source_dimension))
    changes.append("- the components of the vectors were quantized to 8 bits with a scale for every vector;")
    changes.append("- the vocabulary was written to a text file.")
    return "\n".join([
        "Model: %s" % arguments.id,
        "Source: %s" % arguments.source,
        "License: %s" % arguments.license,
        "",
        "This folder is the model prepared for GroupDocs.Search. Changes made to the files of the source:",
    ] + changes + [
        "The model was not trained or changed in any other way.",
        "",
        "The model is a work of its authors and is used under its own license.",
        "",
    ])


def mean_vector(table, ids):
    return np.asarray(table[ids], dtype=np.float64).mean(axis=0)


def cosine(first, second):
    return float(np.dot(first, second) / (np.linalg.norm(first) * np.linalg.norm(second)))


def check(folder, description, tokens, table, tokenizer_path, report):
    """Reads the folder back and compares the vectors with the vectors of the model."""
    with open(os.path.join(folder, "vocab.txt"), encoding="utf-8", newline="") as f:
        lines = f.read().split("\n")
    if lines[-1] != "" or lines[:-1] != tokens:
        raise SystemExit("CHECK FAILED: the vocabulary is not read back as it was written.")
    for item in description["files"]:
        path = os.path.join(folder, item["name"])
        if os.path.getsize(path) != item["size"] or sha256(path) != item["sha256"]:
            raise SystemExit("CHECK FAILED: the file %s does not match its description." % item["name"])

    dimension = description["wordVectors"]["dimension"]
    scales, components = read_vectors(os.path.join(folder, description["wordVectors"]["file"]))
    if components.shape != (len(tokens), dimension):
        raise SystemExit("CHECK FAILED: the table of the vectors is %s." % (components.shape,))
    restored = components.astype(np.float64) * scales.astype(np.float64)[:, None]

    # The direction and the length of every vector of the file against the vector of the model
    worst_cosine, worst_length, empty = 1.0, 0.0, 0
    for start in range(0, len(tokens), 8192):
        rows = np.asarray(table[start:start + 8192, :dimension], dtype=np.float64)
        part = restored[start:start + len(rows)]
        norms = np.linalg.norm(rows, axis=1)
        part_norms = np.linalg.norm(part, axis=1)
        filled = norms > 0
        empty += int((~filled).sum())
        if (part_norms[~filled] != 0).any():
            raise SystemExit("CHECK FAILED: a vector of zeros is not written as zeros.")
        cosines = (rows[filled] * part[filled]).sum(axis=1) / (norms[filled] * part_norms[filled])
        worst_cosine = min(worst_cosine, float(cosines.min()))
        worst_length = max(worst_length, float(np.abs(part_norms[filled] / norms[filled] - 1).max()))
    report.append("Check: the least cosine of a vector of the file and the vector of the model is %.6f; the lengths "
                  "differ by %.4f%% at most; vectors of zeros: %d" % (worst_cosine, worst_length * 100, empty))
    if worst_cosine < 0.99 or worst_length > 0.02:
        raise SystemExit("CHECK FAILED: the vectors of the file differ from the vectors of the model.")

    try:
        import tokenizers
    except ImportError:
        report.append("Check of the sample texts is skipped: the package 'tokenizers' is not installed.")
        return
    reference = tokenizers.Tokenizer.from_file(tokenizer_path)
    reference.no_padding()
    reference.no_truncation()
    report.append("Similarities of sample texts (the whole vectors of the model / the first %d components / "
                  "the file):" % dimension)
    for first, second in SAMPLES:
        first_ids = reference.encode(first, add_special_tokens=False).ids
        second_ids = reference.encode(second, add_special_tokens=False).ids
        whole = cosine(mean_vector(table, first_ids), mean_vector(table, second_ids))
        cut = cosine(mean_vector(table[:, :dimension], first_ids), mean_vector(table[:, :dimension], second_ids))
        written = cosine(restored[first_ids].mean(axis=0), restored[second_ids].mean(axis=0))
        report.append("  %.4f / %.4f / %.4f  %s | %s" % (whole, cut, written, first[:44], second[:44]))
        if abs(cut - written) > 0.01:
            raise SystemExit("CHECK FAILED: the similarity by the file differs from the similarity by the model.")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="Builds the folder of a model of word vectors for GroupDocs.Search.")
    parser.add_argument("--model", default=os.path.join(here, "hf", DEFAULT_NAME),
                        help="the folder of the model of Hugging Face")
    parser.add_argument("--output", default=None, help="the folder of the result")
    parser.add_argument("--dimension", type=int, default=DEFAULT_DIMENSION,
                        help="the number of the first components of a vector that are taken")
    parser.add_argument("--id", default=None, help="the identifier of the model")
    parser.add_argument("--version", default="1.0.0", help="the version of the model")
    parser.add_argument("--license", default="Apache-2.0", help="the identifier of the license of the model")
    parser.add_argument("--source", default=None, help="the address of the source of the model")
    arguments = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    model_folder = os.path.abspath(arguments.model)
    name = os.path.basename(model_folder)
    arguments.id = arguments.id or name
    arguments.source = arguments.source or (DEFAULT_SOURCE if name == DEFAULT_NAME else "unknown")
    folder = os.path.abspath(arguments.output or os.path.join(here, "packages", arguments.id))
    tokenizer_path = find_file(model_folder, "tokenizer.json")
    weights_path = find_file(model_folder, "model.safetensors")

    report = ["Building the folder of a model of word vectors for GroupDocs.Search",
              "Python %s, numpy %s" % (sys.version.split()[0], np.__version__),
              "Model: %s" % model_folder, "Result: %s" % folder]
    settings, tokens = read_tokenizer(tokenizer_path)
    tensor, table = open_vectors(weights_path)
    report.append("Vectors of the model: the tensor %s, %d x %d, %s" % (
        tensor, table.shape[0], table.shape[1], table.dtype))
    if table.shape[0] != len(tokens):
        raise SystemExit("The model has the vectors of %d tokens, and its vocabulary has %d tokens." % (
            table.shape[0], len(tokens)))
    if not 1 <= arguments.dimension <= min(table.shape[1], MAX_DIMENSION):
        raise SystemExit("The dimension must be from 1 to %d." % min(table.shape[1], MAX_DIMENSION))

    # The reader of the vocabulary drops the white space at the end of a line, as the tokenizer of the model does
    stripped = [token.rstrip() for token in tokens]
    changed = [token_id for token_id, token in enumerate(tokens) if token != stripped[token_id]]
    if changed:
        report.append("Tokens written without the white space at the end: %s" % ", ".join(map(str, changed)))
    tokens = stripped
    if any("\n" in token for token in tokens):
        raise SystemExit("A token of the vocabulary has a line feed.")
    if settings["unknownToken"] not in tokens:
        raise SystemExit("The vocabulary has no token %s." % settings["unknownToken"])

    started = time.time()
    scales, components = quantize(table, arguments.dimension)
    report.append("Vectors quantized in %.1f s: %d components of %d; scales from %.6g to %.6g" % (
        time.time() - started, arguments.dimension, table.shape[1], scales.min(), scales.max()))

    prepare_output_folder(folder)
    write_text(os.path.join(folder, "vocab.txt"), "".join(token + "\n" for token in tokens))
    write_vectors(os.path.join(folder, "vectors.bin"), scales, components)
    write_text(os.path.join(folder, "NOTICE.txt"), notice(arguments, table.shape[1]))
    names = ["vocab.txt", "vectors.bin", "NOTICE.txt"]
    for license_file in LICENSE_FILES:
        source = os.path.join(model_folder, license_file)
        if os.path.exists(source) and license_file not in names:
            shutil.copyfile(source, os.path.join(folder, license_file))
            names.append(license_file)

    description = {
        "format": FORMAT,
        "id": arguments.id,
        "version": arguments.version,
        "role": "WordVectors",
        "license": arguments.license,
        "source": arguments.source,
        "tokenizer": settings,
        "wordVectors": {
            "file": "vectors.bin",
            "dimension": arguments.dimension,
            "sourceDimension": int(table.shape[1]),
        },
        "files": [{"name": name, "size": os.path.getsize(os.path.join(folder, name)),
                   "sha256": sha256(os.path.join(folder, name))} for name in names],
    }
    write_text(os.path.join(folder, "model.json"), json.dumps(description, ensure_ascii=False, indent=2) + "\n")
    report.append("Vocabulary: %d tokens" % len(tokens))
    for item in description["files"]:
        report.append("  %-20s %12d bytes  SHA-256 %s" % (item["name"], item["size"], item["sha256"]))
    check(folder, description, tokens, table, tokenizer_path, report)
    report.append("DONE: %s" % folder)
    print("\n".join(report), flush=True)
    write_text(os.path.join(os.path.dirname(folder), os.path.basename(folder) + ".build_report.txt"),
               "\n".join(report) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

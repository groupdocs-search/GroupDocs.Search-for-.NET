"""Builds the folder of a model of neural terms for GroupDocs.Search from the files of the model of Hugging Face
and the network exported to ONNX by export_sparse_onnx.py.

Usage:
    pip install numpy onnxruntime tokenizers
    python build_model_package.py [--model FOLDER] [--onnx FOLDER] [--output FOLDER]
                                  [--variant fp32|int8]
                                  [--id ID] [--version VERSION] [--license LICENSE] [--source URL]

By default the model is taken from "hf/opensearch-neural-sparse-encoding-multilingual-v1" and
"onnx/opensearch-neural-sparse-encoding-multilingual-v1" next to the script, and the folder
"packages/opensearch-neural-sparse-encoding-multilingual-v1" is written. --variant int8 takes "model.int8.onnx", the
network with matrices of 8 bits, and writes the folder with the suffix "-int8". The two variants have the same
identifier and version: an index that is encoded by one of them accepts the other. The folder of an earlier build is
replaced.

The folder of a model has:
    model.json          the description of the model: the tokenizer, the network, the files with sizes and checksums
    vocab.txt           the vocabulary: a token per line, in the order of the identifiers
    query_weights.txt   the weights of the tokens of a query: a number per line, in the order of the identifiers
    model.onnx          the network that converts a passage of a document to the weights of the tokens
    NOTICE.txt          the origin of the model, its license and the changes made
and the license files of the model, if the model of Hugging Face has them.

The script checks the result: it reads the folder back, runs the network for sample passages and compares the tokens
that the script and the tokenizer of Hugging Face give.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time

import numpy as np

FORMAT = 1
DEFAULT_NAME = "opensearch-neural-sparse-encoding-multilingual-v1"
DEFAULT_SOURCE = "https://huggingface.co/opensearch-project/" + DEFAULT_NAME
LICENSE_FILES = ("LICENSE", "LICENSE.txt", "LICENSE.md", "NOTICE", "NOTICE.txt", "NOTICE.md")
NETWORKS = {"fp32": "model.onnx", "int8": "model.int8.onnx"}
PRUNING_RATIO = 0.1

SAMPLES = [
    "Currently New York is rainy.",
    "The lease agreement may be terminated by either party with ninety days written notice.",
    "Договор поставки заключается между поставщиком и покупателем.",
    "Der Mietvertrag kann mit einer Frist von drei Monaten gekündigt werden.",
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


def prepare_output_folder(folder):
    """Makes the folder of a package ready for a build: a new folder is created, and the folder of an earlier build of
    a package is emptied. A folder that has other files and no description of a package stops the build, so that no
    file that the build has not made is deleted."""
    if os.path.isdir(folder):
        if os.listdir(folder) and not os.path.isfile(os.path.join(folder, "model.json")):
            raise SystemExit("The folder %s is not empty and is not the folder of a model package. Give a new or an "
                             "empty folder by --output." % folder)
        try:
            shutil.rmtree(folder)
        except OSError as error:
            raise SystemExit("The folder %s of the earlier build cannot be emptied: %s. Close the applications that "
                             "use the package and run the script again." % (folder, error))
    os.makedirs(folder)


def read_tokenizer(model_folder):
    """The settings of the tokenizer, the tokens in the order of the identifiers and the special tokens."""
    description = read_json(os.path.join(model_folder, "tokenizer.json"))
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

    # A sequence is the start token, the text and the end token
    single = (description.get("post_processor") or {}).get("single") or []
    marks = [item["SpecialToken"]["id"] for item in single if "SpecialToken" in item]
    if len(single) != 3 or len(marks) != 2 or "Sequence" not in single[1]:
        raise SystemExit("The post-processor of the model does not put a text between two special tokens.")
    settings["startToken"], settings["endToken"] = marks
    padding = description.get("padding") or {}
    settings["paddingToken"] = padding.get("pad_token", "[PAD]")
    special = [item["content"] for item in description.get("added_tokens", []) if item.get("special")]
    for token in (settings["paddingToken"], settings["unknownToken"], settings["startToken"], settings["endToken"]):
        if token not in special:
            special.append(token)
    settings["specialTokens"] = sorted(special, key=lambda token: vocabulary[token])
    limit = int((description.get("truncation") or {}).get("max_length") or 0)
    return settings, tokens, limit


def read_query_weights(model_folder, tokens):
    """The weights of the tokens of a query in the order of the identifiers."""
    weights = read_json(os.path.join(model_folder, "idf.json"))
    # The file of the weights can name a token as the line of "vocab.txt" names it, with the white space at its end
    lines = None
    path = os.path.join(model_folder, "vocab.txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8", newline="") as f:
            lines = f.read().split("\n")
    result = np.zeros(len(tokens), dtype=np.float32)
    for token_id, token in enumerate(tokens):
        weight = weights.get(token)
        if weight is None and lines is not None and token_id < len(lines):
            weight = weights.get(lines[token_id])
        if weight is None:
            raise SystemExit("The file idf.json has no weight of the token %d (%r)." % (token_id, token))
        if not 0 <= weight <= 1000000:
            raise SystemExit("The weight of the token %d (%r) is not a number from 0 to 1000000." % (token_id, token))
        result[token_id] = weight
    return result


def notice(arguments):
    changes = ["- the network was converted to the ONNX format;"]
    if arguments.variant != "fp32":
        changes.append("- the matrices of the network were quantized to 8 bits;")
    changes.append("- the vocabulary and the weights of the tokens of a query were written to text files.")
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


def check(folder, description, tokens, query_weights, model_folder, report):
    """Reads the folder back and runs the network."""
    import onnxruntime
    import tokenizers

    with open(os.path.join(folder, "vocab.txt"), encoding="utf-8", newline="") as f:
        lines = f.read().split("\n")
    if lines[-1] != "" or lines[:-1] != tokens:
        raise SystemExit("CHECK FAILED: the vocabulary is not read back as it was written.")
    with open(os.path.join(folder, "query_weights.txt"), encoding="utf-8", newline="") as f:
        read = np.array([float(line) for line in f.read().split("\n")[:-1]], dtype=np.float32)
    if read.shape != query_weights.shape or not np.array_equal(read, query_weights):
        raise SystemExit("CHECK FAILED: the weights of the tokens of a query are not read back as they were written.")
    for item in description["files"]:
        path = os.path.join(folder, item["name"])
        if os.path.getsize(path) != item["size"] or sha256(path) != item["sha256"]:
            raise SystemExit("CHECK FAILED: the file %s does not match its description." % item["name"])

    reference = tokenizers.Tokenizer.from_file(os.path.join(model_folder, "tokenizer.json"))
    reference.no_padding()
    reference.no_truncation()
    settings = description["tokenizer"]
    identifiers = {token: token_id for token_id, token in enumerate(tokens)}
    special = [identifiers[token] for token in settings["specialTokens"]]
    network = description["network"]
    started = time.time()
    session = onnxruntime.InferenceSession(os.path.join(folder, network["file"]), providers=["CPUExecutionProvider"])
    names = [item.name for item in session.get_inputs()]
    if sorted(names) != sorted([network["tokenInput"], network["maskInput"]]):
        raise SystemExit("CHECK FAILED: the inputs of the network are %s." % ", ".join(names))
    report.append("Check: the network is loaded in %.1f s" % (time.time() - started))
    for text in SAMPLES:
        ids = reference.encode(text).ids
        if ids[0] != identifiers[settings["startToken"]] or ids[-1] != identifiers[settings["endToken"]]:
            raise SystemExit("CHECK FAILED: a sequence does not start and end with the special tokens.")
        output = session.run([network["output"]], {
            network["tokenInput"]: np.array([ids], dtype=np.int64),
            network["maskInput"]: np.ones((1, len(ids)), dtype=np.int64)})[0]
        if output.shape != (1, network["outputSize"]) or not np.isfinite(output).all() or output.min() < 0:
            raise SystemExit("CHECK FAILED: the output of the network is not the weights of the tokens.")
        row = output[0].copy()
        row[special] = 0
        row[row < row.max() * description["neuralTerms"]["pruningRatio"]] = 0
        top = np.argsort(-row)[:8]
        report.append("  %-60s %4d terms: %s" % (
            text[:60], int((row > 0).sum()), " ".join("%s %.2f" % (tokens[i], row[i]) for i in top if row[i] > 0)))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="Builds the folder of a model of neural terms for GroupDocs.Search.")
    parser.add_argument("--model", default=os.path.join(here, "hf", DEFAULT_NAME),
                        help="the folder of the model of Hugging Face")
    parser.add_argument("--onnx", default=None, help="the folder of the network exported to ONNX")
    parser.add_argument("--output", default=None, help="the folder of the result")
    parser.add_argument("--variant", default="fp32", choices=sorted(NETWORKS), help="the variant of the network")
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
    onnx_folder = os.path.abspath(arguments.onnx or os.path.join(here, "onnx", name))
    network_source = os.path.join(onnx_folder, NETWORKS[arguments.variant])
    if not os.path.exists(network_source):
        raise SystemExit("The network is not found: %s. Run export_sparse_onnx.py%s first." % (
            network_source, "" if arguments.variant == "fp32" else " --int8"))
    suffix = "" if arguments.variant == "fp32" else "-" + arguments.variant
    folder = os.path.abspath(arguments.output or os.path.join(here, "packages", arguments.id + suffix))

    report = ["Building the folder of a model of neural terms for GroupDocs.Search", "Model: %s" % model_folder,
              "Network: %s" % network_source, "Result: %s" % folder]
    settings, tokens, limit = read_tokenizer(model_folder)
    config = read_json(os.path.join(model_folder, "config.json"))
    positions = int(config["max_position_embeddings"])
    max_token_count = min(limit, positions) if limit else positions

    # The reader of the vocabulary drops the white space at the end of a line, as the tokenizer of the model does
    stripped = [token.rstrip() for token in tokens]
    changed = [token_id for token_id, token in enumerate(tokens) if token != stripped[token_id]]
    if changed:
        report.append("Tokens written without the white space at the end: %s" % ", ".join(map(str, changed)))
    tokens = stripped
    if any("\n" in token for token in tokens):
        raise SystemExit("A token of the vocabulary has a line feed.")
    for key in ("unknownToken", "startToken", "endToken", "paddingToken"):
        if settings[key] not in tokens:
            raise SystemExit("The vocabulary has no token %s." % settings[key])
    query_weights = read_query_weights(model_folder, tokens)

    prepare_output_folder(folder)
    write_text(os.path.join(folder, "vocab.txt"), "".join(token + "\n" for token in tokens))
    # The shortest text of the double-precision value of a weight is read back exactly on every platform
    write_text(os.path.join(folder, "query_weights.txt"), "".join(repr(float(w)) + "\n" for w in query_weights))
    started = time.time()
    shutil.copyfile(network_source, os.path.join(folder, "model.onnx"))
    report.append("Network copied in %.1f s" % (time.time() - started))
    write_text(os.path.join(folder, "NOTICE.txt"), notice(arguments))
    names = ["vocab.txt", "query_weights.txt", "model.onnx", "NOTICE.txt"]
    for license_file in LICENSE_FILES:
        source = os.path.join(model_folder, license_file)
        if os.path.exists(source) and license_file not in names:
            shutil.copyfile(source, os.path.join(folder, license_file))
            names.append(license_file)

    description = {
        "format": FORMAT,
        "id": arguments.id,
        "version": arguments.version,
        "role": "NeuralTerms",
        "license": arguments.license,
        "source": arguments.source,
        "tokenizer": settings,
        "network": {
            "format": "onnx",
            "file": "model.onnx",
            "precision": "fp32" if arguments.variant == "fp32" else "int8",
            "tokenInput": "input_ids",
            "maskInput": "attention_mask",
            "output": "weights",
            "outputSize": len(tokens),
            "maxTokenCount": max_token_count,
        },
        "neuralTerms": {
            "queryWeights": "query_weights.txt",
            "pruningRatio": PRUNING_RATIO,
        },
        "files": [{"name": name, "size": os.path.getsize(os.path.join(folder, name)),
                   "sha256": sha256(os.path.join(folder, name))} for name in names],
    }
    write_text(os.path.join(folder, "model.json"), json.dumps(description, ensure_ascii=False, indent=2) + "\n")
    report.append("Vocabulary: %d tokens; a sequence has up to %d tokens; special tokens: %s" % (
        len(tokens), max_token_count, " ".join(settings["specialTokens"])))
    report.append("Weights of the tokens of a query: from %.6g to %.6g" % (query_weights.min(), query_weights.max()))
    for item in description["files"]:
        report.append("  %-20s %12d bytes  SHA-256 %s" % (item["name"], item["size"], item["sha256"]))
    check(folder, description, tokens, query_weights, model_folder, report)
    report.append("DONE: %s" % folder)
    print("\n".join(report), flush=True)
    write_text(os.path.join(os.path.dirname(folder), os.path.basename(folder) + ".build_report.txt"),
               "\n".join(report) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

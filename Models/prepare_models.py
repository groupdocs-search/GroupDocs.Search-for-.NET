"""Prepares the model packages of the AI search of GroupDocs.Search with one command: downloads the source files of
the models from Hugging Face, converts them to the form that the library reads, and checks the result against the
source models. The packages are written to the folder "packages" next to this script, a folder per package; the
examples of GroupDocs.Search load the packages from there.

Usage:
    pip install -r requirements.txt
    python prepare_models.py [--models KEYS] [--neural-terms-precision int8|fp32|both] [--skip-download] [--force]

The models (--models, the keys separated by commas; all four by default) and their packages:
    word-vectors     static-similarity-mrl-multilingual-v1, 55 MB: the vectors of words for the passage vectors
                     channel and for the semantic expansion of queries. No runtime of neural networks is needed
    neural-terms     opensearch-neural-sparse-encoding-multilingual-v1-int8, 177 MB: the neural terms channel, with
                     a network of 8-bit weights. --neural-terms-precision fp32 builds the package of the full network
                     instead, opensearch-neural-sparse-encoding-multilingual-v1, 673 MB; both builds the two packages
    passage-vectors  multilingual-e5-small, 476 MB: the neural network of the vectors of passages
    reranker         mmarco-mMiniLMv2-L12-H384-v1, 477 MB: the neural network that reorders the best passages

All four models take about 2.1 GB of downloads and 4.2 GB of the disk: the source files in "hf", the networks of the
neural terms model in "onnx" and the packages. The packages do not need the other two folders, which can be deleted
afterwards. The neural terms model needs about 3.5 GB of free memory, the other models about 2.5 GB. After the
download, the preparation takes one or two minutes on a processor with two cores.

A model whose packages are in the folder already is not prepared again, unless --force is given. --skip-download
takes the source files that the folder "hf" has, for example the files copied from another computer.

The steps are run by the other scripts of this folder, so a step can be repeated with other options by its script:
    download_models.py             downloads the source files of the models
    export_sparse_onnx.py          converts the neural terms model to ONNX, with --int8 also to 8-bit weights
    build_model_package.py         builds the package of the neural terms model
    build_word_vectors_package.py  builds the package of the word vectors model
    build_dense_package.py         builds the package of a neural model of vectors or of a reranker
"""
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SPARSE = "opensearch-neural-sparse-encoding-multilingual-v1"
DOCUMENTATION = "https://docs.groupdocs.com/search/net/ai-search-models/"
MB = 1000000


class Model(object):
    def __init__(self, key, source, download_size, modules):
        self.key = key
        # The folder of the source files in "hf"
        self.source = source
        self.download_size = download_size
        # The Python packages that the steps import
        self.modules = modules


MODELS = [
    Model("word-vectors", "static-similarity-mrl-multilingual-v1", 440 * MB, ["numpy"]),
    Model("neural-terms", SPARSE, 680 * MB, ["numpy", "onnx", "onnxruntime", "safetensors", "tokenizers"]),
    Model("passage-vectors", "multilingual-e5-small", 500 * MB, ["numpy", "onnx", "onnxruntime", "tokenizers"]),
    Model("reranker", "mmarco-mMiniLMv2-L12-H384-v1", 490 * MB, ["numpy", "onnx", "onnxruntime", "tokenizers"]),
]
KEYS = [model.key for model in MODELS]

# The sizes of the packages and of the networks of the neural terms model that are written to "onnx"
PACKAGE_SIZES = {
    "static-similarity-mrl-multilingual-v1": 56 * MB,
    SPARSE + "-int8": 177 * MB,
    SPARSE: 673 * MB,
    "multilingual-e5-small": 477 * MB,
    "mmarco-mMiniLMv2-L12-H384-v1": 477 * MB,
}
SPARSE_NETWORK_SIZES = {"fp32": 670 * MB, "int8": 174 * MB}


def script(name):
    return os.path.join(HERE, name)


def packages_of(model, precision):
    """The names of the folders of the packages that are built of a model."""
    if model.key != "neural-terms":
        return [model.source]
    names = []
    if precision in ("int8", "both"):
        names.append(SPARSE + "-int8")
    if precision in ("fp32", "both"):
        names.append(SPARSE)
    return names


def steps_of(model, precision):
    """The commands that build the packages of a model from its source files."""
    source = os.path.join(HERE, "hf", model.source)
    if model.key == "word-vectors":
        return [[script("build_word_vectors_package.py"), "--model", source]]
    if model.key == "neural-terms":
        steps = [[script("export_sparse_onnx.py"), "--model", source] + ([] if precision == "fp32" else ["--int8"])]
        if precision in ("int8", "both"):
            steps.append([script("build_model_package.py"), "--model", source, "--variant", "int8"])
        if precision in ("fp32", "both"):
            steps.append([script("build_model_package.py"), "--model", source, "--variant", "fp32"])
        return steps
    if model.key == "passage-vectors":
        return [[script("build_dense_package.py"), "--model", source, "--pooling", "mean", "--max-tokens", "512",
                 "--license", "MIT", "--query-prefix", "query: ", "--document-prefix", "passage: ",
                 "--source", "https://huggingface.co/intfloat/multilingual-e5-small"]]
    return [[script("build_dense_package.py"), "--model", source, "--max-tokens", "512", "--license", "Apache-2.0",
             "--source", "https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"]]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_description(folder):
    with open(os.path.join(folder, "model.json"), encoding="utf-8-sig") as f:
        return json.load(f)


def find_damage(folder):
    """What is wrong with the folder of a package; None if it is a whole package: its description lists the files
    that the folder has, with their sizes and checksums."""
    if not os.path.isfile(os.path.join(folder, "model.json")):
        return "there is no package"
    try:
        files = read_description(folder)["files"]
    except (ValueError, KeyError, TypeError):
        return "the description model.json is not valid"
    for item in files:
        path = os.path.join(folder, item["name"])
        if not os.path.isfile(path) or os.path.getsize(path) != item["size"]:
            return "the file %s is missing or has another size" % item["name"]
        if sha256(path) != item["sha256"]:
            return "the file %s is damaged" % item["name"]
    return None


def folder_size(folder):
    total = 0
    for directory, _, files in os.walk(folder):
        for name in files:
            total += os.path.getsize(os.path.join(directory, name))
    return total


def disk_need(model, precision, download):
    """The bytes that the preparation of a model writes to the disk."""
    need = sum(PACKAGE_SIZES[name] for name in packages_of(model, precision))
    if model.key == "neural-terms":
        need += SPARSE_NETWORK_SIZES["fp32"] + (0 if precision == "fp32" else SPARSE_NETWORK_SIZES["int8"])
    if download:
        source = os.path.join(HERE, "hf", model.source)
        need += max(model.download_size - (folder_size(source) if os.path.isdir(source) else 0), 0)
    return need


def run(command, title):
    """Runs a script of this folder; returns False if it fails."""
    print("")
    print("=" * 118)
    print(title)
    words = [os.path.relpath(item, HERE) if os.path.isabs(item) else item for item in command]
    print("> python " + " ".join('"%s"' % word if " " in word else word for word in words))
    print("=" * 118, flush=True)
    environment = dict(os.environ)
    environment["PYTHONIOENCODING"] = "utf-8"
    started = time.time()
    code = subprocess.call([sys.executable] + command, cwd=HERE, env=environment)
    print("-- %s in %.0f s" % ("done" if code == 0 else "FAILED with the code %d" % code, time.time() - started),
          flush=True)
    return code == 0


def main():
    parser = argparse.ArgumentParser(
        description="Prepares the model packages of the AI search of GroupDocs.Search: downloads, converts and "
                    "checks the models.")
    parser.add_argument("--models", default=",".join(KEYS),
                        help="the models, separated by commas: %s (all by default)" % ", ".join(KEYS))
    parser.add_argument("--neural-terms-precision", default="int8", choices=["int8", "fp32", "both"],
                        help="the network of the neural terms package: 8-bit weights (the default), 32-bit numbers "
                             "or both packages")
    parser.add_argument("--skip-download", action="store_true",
                        help="use the source files that the folder \"hf\" has, without downloading")
    parser.add_argument("--force", action="store_true", help="prepare the models whose packages exist already")
    arguments = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10 or later is needed; this is Python %s." % sys.version.split()[0])

    keys = [key.strip() for key in arguments.models.split(",") if key.strip()]
    for key in keys:
        if key not in KEYS:
            raise SystemExit("The model '%s' is not known. The models: %s." % (key, ", ".join(KEYS)))
    if not keys:
        raise SystemExit("No model is given. The models: %s." % ", ".join(KEYS))
    models = [model for model in MODELS if model.key in keys]
    precision = arguments.neural_terms_precision
    packages = os.path.join(HERE, "packages")
    started = time.time()

    # The models whose packages exist and are whole are not prepared again
    todo = []
    ready = []
    for model in models:
        damage = [(name, find_damage(os.path.join(packages, name))) for name in packages_of(model, precision)]
        if not arguments.force and all(problem is None for _, problem in damage):
            ready.extend(name for name, _ in damage)
            print("The package of %s is prepared already: %s" % (model.key, ", ".join(name for name, _ in damage)))
        else:
            todo.append(model)
    if not todo:
        print("Nothing to do: --force prepares the models again.")

    # The Python packages and the disk space that the steps need
    needed = set(module for model in todo for module in model.modules)
    if todo and not arguments.skip_download:
        needed.add("huggingface_hub")
    missing = sorted(module for module in needed if importlib.util.find_spec(module) is None)
    if missing:
        raise SystemExit("The Python packages %s are not installed. Install the packages of this folder:\n"
                         "    pip install -r requirements.txt" % ", ".join(missing))
    need = sum(disk_need(model, precision, not arguments.skip_download) for model in todo)
    free = shutil.disk_usage(HERE).free
    if need > free:
        raise SystemExit("The preparation needs about %.1f GB of free space on the disk of %s, and %.1f GB is free."
                         % (need / 1e9, HERE, free / 1e9))

    built = []
    if todo and not arguments.skip_download:
        command = [script("download_models.py"), "--models", ",".join(model.key for model in todo)]
        if not run(command, "Downloading the source files of the models from Hugging Face"):
            print("")
            print("The download has failed. Run the script again: the download continues where it stopped.")
            return 1
    for model in todo:
        source = os.path.join(HERE, "hf", model.source)
        if not os.path.isdir(source):
            print("")
            print("The source files of %s are not found: %s. Run the script without --skip-download." % (
                model.key, source))
            return 1
        for command in steps_of(model, precision):
            if not run(command, "Preparing the model %s: %s" % (model.key, os.path.basename(command[0]))):
                print("")
                print("The preparation of %s has failed: see the messages above. The failed step is repeated by "
                      "the command above, in the folder %s." % (model.key, HERE))
                return 1
        for name in packages_of(model, precision):
            problem = find_damage(os.path.join(packages, name))
            if problem is not None:
                print("")
                print("The package %s is not made: %s." % (name, problem))
                return 1
            built.append(name)

    print("")
    print("Model packages in %s:" % packages)
    for name in built + ready:
        folder = os.path.join(packages, name)
        role = read_description(folder)["role"]
        state = "prepared now" if name in built else "prepared before"
        print("    %-56s %-15s %6.0f MB  %s" % (name, role, folder_size(folder) / 1e6, state))
    print("")
    print("The examples of GroupDocs.Search load the packages from this folder. An application loads a package by")
    print("ModelPackage.Load with the path of the folder of the package; copy the folder as it is, with the file")
    print("NOTICE.txt. More: %s" % DOCUMENTATION)
    print("Done in %.0f s." % (time.time() - started))
    return 0


if __name__ == "__main__":
    sys.exit(main())

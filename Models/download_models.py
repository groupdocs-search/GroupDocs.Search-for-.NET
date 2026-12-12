"""Downloads from Hugging Face the source files of the models that GroupDocs.Search is tested with: the files that
the scripts of this folder make the model packages of.

The files of a model are saved to the folder "hf/<name of the model>" next to this script. Only the files that the
preparation of a package reads are downloaded, and of the revision of the model that the packages were tested with.
A download that is interrupted is continued by the next run of the script.

Usage:
    pip install -r requirements.txt
    python download_models.py [--models KEYS] [--quantized] [--latest]

The models (--models, the keys separated by commas; all four by default):
    word-vectors     sentence-transformers/static-similarity-mrl-multilingual-v1, Apache-2.0, 440 MB
    neural-terms     opensearch-project/opensearch-neural-sparse-encoding-multilingual-v1, Apache-2.0, 680 MB
    passage-vectors  intfloat/multilingual-e5-small, MIT, 500 MB
    reranker         cross-encoder/mmarco-mMiniLMv2-L12-H384-v1, Apache-2.0, 490 MB

--quantized also downloads the variants of the networks of passage-vectors and reranker with weights of 8 bits that
their publishers give (120 MB each; the reranker has four of them). The packages of this folder do not use them:
they are needed only for a package with such a network, see build_dense_package.py.

--latest takes the latest revision of a model instead of the tested one. A package of another revision can give other
results, so give it another version when it is built (--version of the build scripts): an index accepts only the
model that has encoded its documents.

A proxy server is set by the environment variable HTTPS_PROXY, a mirror of Hugging Face by HF_ENDPOINT, and a token
of Hugging Face, which raises the limits of the downloads, by HF_TOKEN.
"""
import argparse
import os
import sys

# The files of a model that is converted to ONNX by export_sparse_onnx.py or read by build_word_vectors_package.py
WEIGHT_FILES = ["*.json", "*.txt", "*.md", "LICENSE*", "NOTICE*"]
# The files of a model whose publisher gives the network in the ONNX format, for build_dense_package.py
NETWORK_FILES = ["*.json", "*.txt", "*.md", "LICENSE*", "NOTICE*", "onnx/model.onnx", "onnx/model.onnx_data"]
QUANTIZED_FILES = ["onnx/model_qint8_*.onnx", "onnx/model_quint8_*.onnx"]


class Model(object):
    def __init__(self, key, repository, revision, license_id, patterns, required):
        self.key = key
        self.repository = repository
        self.revision = revision
        self.license = license_id
        self.patterns = patterns
        # The files without which the package cannot be built; a tuple lists the places of one file
        self.required = required

    @property
    def name(self):
        return self.repository.split("/")[1]


# The revisions are those that the packages of GroupDocs.Search were built and tested with
MODELS = [
    Model("word-vectors", "sentence-transformers/static-similarity-mrl-multilingual-v1",
          "b68f4122911bcffcd6e1f695f2d99cd6788972d8", "Apache-2.0",
          WEIGHT_FILES + ["*.safetensors"],
          [("tokenizer.json", "0_StaticEmbedding/tokenizer.json"),
           ("model.safetensors", "0_StaticEmbedding/model.safetensors")]),
    Model("neural-terms", "opensearch-project/opensearch-neural-sparse-encoding-multilingual-v1",
          "1e0f096c2b51c234f1d20725c793e1b5b6d556db", "Apache-2.0",
          WEIGHT_FILES + ["model.safetensors"],
          ["config.json", "model.safetensors", "tokenizer.json", "idf.json"]),
    Model("passage-vectors", "intfloat/multilingual-e5-small",
          "614241f622f53c4eeff9890bdc4f31cfecc418b3", "MIT",
          NETWORK_FILES, ["tokenizer.json", "onnx/model.onnx"]),
    Model("reranker", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
          "1427fd652930e4ba29e8149678df786c240d8825", "Apache-2.0",
          NETWORK_FILES, ["tokenizer.json", "onnx/model.onnx"]),
]
KEYS = [model.key for model in MODELS]


def parse_keys(text):
    """The keys of the models of a list separated by commas, in the order of MODELS."""
    keys = [key.strip() for key in text.split(",") if key.strip()]
    for key in keys:
        if key not in KEYS:
            raise SystemExit("The model '%s' is not known. The models: %s." % (key, ", ".join(KEYS)))
    if not keys:
        raise SystemExit("No model is given. The models: %s." % ", ".join(KEYS))
    return [key for key in KEYS if key in keys]


def list_files(folder):
    total = 0
    for directory, names, files in os.walk(folder):
        names[:] = sorted(name for name in names if name != ".cache")
        for name in sorted(files):
            path = os.path.join(directory, name)
            size = os.path.getsize(path)
            total += size
            print("    %12d  %s" % (size, os.path.relpath(path, folder).replace(os.sep, "/")))
    print("    %12d  bytes in all" % total)


def missing_files(model, folder):
    """The required files of a model that the folder does not have."""
    missing = []
    for item in model.required:
        places = item if isinstance(item, tuple) else (item,)
        if not any(os.path.isfile(os.path.join(folder, *place.split("/"))) for place in places):
            missing.append(places[0])
    return missing


def main():
    parser = argparse.ArgumentParser(
        description="Downloads from Hugging Face the source files of the models of the AI search of GroupDocs.Search.")
    parser.add_argument("--models", default=",".join(KEYS),
                        help="the models, separated by commas: %s (all by default)" % ", ".join(KEYS))
    parser.add_argument("--quantized", action="store_true",
                        help="also download the networks with weights of 8 bits of passage-vectors and reranker")
    parser.add_argument("--latest", action="store_true",
                        help="take the latest revision of a model instead of the tested one")
    arguments = parser.parse_args()
    keys = parse_keys(arguments.models)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        import huggingface_hub
        from huggingface_hub import snapshot_download
    except ImportError:
        raise SystemExit("The package huggingface_hub is not installed: pip install -r requirements.txt")

    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hf")
    print("Python %s, huggingface_hub %s" % (sys.version.split()[0], huggingface_hub.__version__))
    failed = False
    for model in MODELS:
        if model.key not in keys:
            continue
        folder = os.path.join(root, model.name)
        patterns = list(model.patterns)
        if arguments.quantized and "onnx/model.onnx" in patterns:
            patterns += QUANTIZED_FILES
        revision = None if arguments.latest else model.revision
        print("Downloading %s (%s), the revision %s" % (
            model.repository, model.license, revision or "latest"), flush=True)
        try:
            snapshot_download(model.repository, revision=revision, local_dir=folder, allow_patterns=patterns)
        except Exception as error:
            print("The model is not downloaded: %s: %s" % (type(error).__name__, error))
            print("Check the connection to huggingface.co and run the script again: it continues the download.")
            return 1
        print("Saved to %s" % folder)
        list_files(folder)
        missing = missing_files(model, folder)
        if missing:
            failed = True
            print("    The model has no file %s: its package cannot be built." % ", ".join(missing))
    if failed:
        return 1
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

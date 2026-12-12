# Models for the AI search

The search by meaning of [GroupDocs.Search for .NET](https://products.groupdocs.com/search/net) uses open models of their authors, which the library reads as model packages. The models are not delivered with GroupDocs.Search. The scripts of this folder make the packages from the files that the authors publish on Hugging Face: they download the files, convert them to the form that the library reads, and check the result against the source model.

The models, the scripts and their options are described in the documentation: [Models for AI search](https://docs.groupdocs.com/search/net/ai-search-models/#preparing-model-packages).

## Quick start

The scripts need [Python](https://www.python.org/downloads/) 3.10 or later. In this folder:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python prepare_models.py
```

On Linux and macOS, the environment is activated by `source .venv/bin/activate`. The packages appear in the `packages` subfolder, where the [AI search examples](../Examples/GroupDocs.Search.Examples.CSharp/AdvancedUsage/AISearch) load them from.

All four models take about 2.1 GB of downloads, 4.2 GB of the disk and up to 3.5 GB of memory. Prepare only the models that you use, by their keys; for example, the word vectors model alone is enough for the search by meaning:

```
python prepare_models.py --models word-vectors
```

## Packages

| Key | Package | Role | Size | License |
| --- | --- | --- | --- | --- |
| `word-vectors` | [static-similarity-mrl-multilingual-v1](https://huggingface.co/sentence-transformers/static-similarity-mrl-multilingual-v1) | WordVectors | 55 MB | Apache-2.0 |
| `neural-terms` | [opensearch-neural-sparse-encoding-multilingual-v1](https://huggingface.co/opensearch-project/opensearch-neural-sparse-encoding-multilingual-v1), 8-bit weights | NeuralTerms | 177 MB | Apache-2.0 |
| `passage-vectors` | [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) | PassageVectors | 476 MB | MIT |
| `reranker` | [mmarco-mMiniLMv2-L12-H384-v1](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1) | Reranker | 477 MB | Apache-2.0 |

An application loads a package by `ModelPackage.Load` with the path of its folder. The networks of the neural terms model, of the neural model of vectors and of the reranker are run by a runtime of neural networks: the [OnnxModelRuntime.cs](../Examples/GroupDocs.Search.Examples.CSharp/AdvancedUsage/AISearch/OnnxModelRuntime.cs) file of the examples with the package of ONNX Runtime.

## Licenses

The models are works of their authors, published under the licenses of the table above. A package is a converted copy of a model: its `NOTICE.txt` file names the source, the license and the changes made. If you distribute a package with your application, follow the license of its model. The scripts of this folder are distributed under the license of this repository.

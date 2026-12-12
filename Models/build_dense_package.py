"""Builds the folder of a model for GroupDocs.Search from the files of a model of Hugging Face and its network in the
ONNX format: a model that converts texts into vectors (the role PassageVectors) or a model that reads a query and a
passage together and orders passages (the role Reranker).

Usage:
    pip install numpy onnx onnxruntime tokenizers
    python build_dense_package.py --model FOLDER [--onnx FILE] [--output FOLDER]
                                  [--role PassageVectors|Reranker] [--pooling cls|mean] [--no-normalize]
                                  [--query-prefix TEXT] [--document-prefix TEXT] [--max-tokens N]
                                  [--id ID] [--version VERSION] [--license LICENSE] [--source URL]

--model is the folder of the model of Hugging Face with "tokenizer.json". --onnx is the network; by default it is
"onnx/model.onnx" of the folder of the model. The network takes "input_ids" and "attention_mask" (and
"token_type_ids", if it has such an input) and gives the states of the tokens ("last_hidden_state" or
"token_embeddings"), the vector of a text ("sentence_embedding") or, for a model that orders passages, "logits".

What the script does:
    - writes the tokenizer in the form that GroupDocs.Search reads. Two types are supported: WordPiece of the BERT
      models and Unigram of the SentencePiece kind (XLM-RoBERTa and the models built on it). The vocabulary of
      a Unigram tokenizer is written to "vocabulary.tsv", a piece per line with its score, and the table of the
      normalization of the texts to "normalization.bin", as it is;
    - completes the network, so that it returns one row of numbers for a text: the states of the tokens are pooled
      (--pooling: "cls" takes the state of the first token, "mean" takes the mean of the states of the tokens) and
      the vector is brought to the length 1 (unless --no-normalize); the logits of a model that orders passages
      become one number for a pair. The weights of the network are not changed;
    - checks the result: compares the tokens that the rules of GroupDocs.Search give with the tokens of the
      tokenizer of Hugging Face on sample texts, runs the completed network and compares its output with the
      output of the source network;
    - writes "selftest.json": sample texts with the vectors (or the scores) that the source model gives for them.
      GroupDocs.Search with a runtime of neural networks has to give the same values for these texts: the file
      checks a runtime of your own or a run on a video card.

The folder of the result, which replaces the folder of an earlier build, has:
    model.json          the description of the model
    vocabulary.tsv      (Unigram) the pieces with their scores, in the order of the identifiers
    normalization.bin   (Unigram) the table of the normalization of the texts
    vocab.txt           (WordPiece) the vocabulary: a token per line
    model.onnx          the network (and the file of its weights, if the network keeps them apart)
    selftest.json       sample texts and what the model gives for them
    NOTICE.txt          the origin of the model, its license and the changes made
and the license files of the model, if the folder of the model has them.
"""
import argparse
import base64
import json
import os
import shutil
import struct
import sys

import numpy as np
import onnx
from onnx import TensorProto, helper

from build_model_package import LICENSE_FILES, prepare_output_folder, read_json, read_tokenizer, sha256, write_text

FORMAT = 1
SPACE = "▁"
UNKNOWN_PENALTY = np.float32(10.0)
OUTPUT_NAME = {"PassageVectors": "embedding", "Reranker": "score"}

SAMPLES = [
    "Currently New York is rainy.",
    "The lease agreement may be terminated by either party with ninety days written notice.",
    "What is the notice period for early termination of the contract?",
    "Договор поставки заключается между поставщиком и покупателем.",
    "Der Mietvertrag kann mit einer Frist von drei Monaten gekündigt werden.",
    "El contrato de arrendamiento se renueva automáticamente cada año.",
    "Le locataire doit payer le loyer avant le cinq de chaque mois.",
    "合同可由任何一方提前三个月书面通知终止。",
    "契約は、いずれかの当事者が書面で通知することにより解除できます。",
    "Invoice No. 2024-0153: total amount due 1,250.00 EUR, payable within 30 days.",
    "e-mail: john.smith@example.com, tel. +1 (555) 010-9999",
    "x",
]
QUERY = "When can the lease be terminated?"


def escape_piece(piece):
    """A piece as it is written to a line of the vocabulary."""
    out = []
    for ch in piece:
        code = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif code < 0x20 or 0x7F <= code <= 0x9F or code in (0x2028, 0x2029) or 0xD800 <= code <= 0xDFFF:
            out.append("\\u%04x" % code)
        else:
            out.append(ch)
    return "".join(out)


def find_normalizers(normalizer):
    if not normalizer:
        return []
    if normalizer.get("type") == "Sequence":
        return list(normalizer.get("normalizers") or [])
    return [normalizer]


def read_unigram(description):
    """The settings of a Unigram tokenizer of Hugging Face, its pieces, their scores and the table of the
    normalization."""
    model = description["model"]
    if model.get("byte_fallback"):
        raise SystemExit("The tokenizer divides unknown characters into bytes (byte_fallback): it is not supported.")
    pieces = [item[0] for item in model["vocab"]]
    scores = [float(np.float32(item[1])) for item in model["vocab"]]
    unknown_id = model.get("unk_id")
    if unknown_id is None or not 0 <= unknown_id < len(pieces):
        raise SystemExit("The tokenizer has no unknown token.")

    charsmap = b""
    removes_spaces = False
    for item in find_normalizers(description.get("normalizer")):
        kind = item.get("type")
        if kind == "Precompiled":
            charsmap = base64.b64decode(item["precompiled_charsmap"])
        elif kind == "Replace" and (item.get("pattern") or {}).get("Regex") == " {2,}" \
                and item.get("content") in (" ", SPACE):
            removes_spaces = True
        elif kind == "Strip":
            removes_spaces = True
        else:
            raise SystemExit("The step '%s' of the normalizer of the tokenizer is not supported." % kind)

    pre = description.get("pre_tokenizer") or {}
    steps = pre.get("pretokenizers") if pre.get("type") == "Sequence" else [pre]
    metaspace = None
    for step in steps:
        if step.get("type") == "Metaspace":
            metaspace = step
        elif step.get("type") != "WhitespaceSplit":
            raise SystemExit("The step '%s' of the pre-tokenizer is not supported." % step.get("type"))
    if metaspace is None or metaspace.get("replacement", SPACE) != SPACE:
        raise SystemExit("The pre-tokenizer of the tokenizer is not Metaspace with the mark U+2581.")
    scheme = metaspace.get("prepend_scheme")
    if scheme is None:
        scheme = "always" if metaspace.get("add_prefix_space", True) else "never"

    start, end, separator = read_template(description.get("post_processor") or {})
    padding = (description.get("padding") or {}).get("pad_token")

    # The tokens that are added to the model have identifiers of their own: some are in the vocabulary, some
    # follow it
    special = []
    for item in sorted(description.get("added_tokens", []), key=lambda added: added["id"]):
        token_id, content = item["id"], item["content"]
        if token_id < len(pieces):
            if pieces[token_id] != content:
                raise SystemExit("The added token '%s' has the identifier of the piece '%s'."
                                 % (content, pieces[token_id]))
        elif token_id == len(pieces):
            pieces.append(content)
            scores.append(0.0)
        else:
            raise SystemExit("The identifiers of the added tokens do not follow the vocabulary in a row.")
        if item.get("special") or content in (start, end, padding):
            special.append(content)

    if padding is None:
        padding = "<pad>" if "<pad>" in pieces else None
    if padding is None or padding not in pieces:
        raise SystemExit("The padding token of the tokenizer is not found.")
    unknown = pieces[unknown_id]
    for token in (padding, unknown, start, end):
        if token not in pieces:
            raise SystemExit("The vocabulary does not have the token '%s'." % token)
        if token not in special:
            special.append(token)
    settings = {
        "type": "Unigram",
        "vocabulary": "vocabulary.tsv",
        "addDummyPrefix": scheme in ("always", "first"),
        "removeExtraWhitespaces": removes_spaces,
        "unknownToken": unknown,
        "startToken": start,
        "endToken": end,
        "paddingToken": padding,
        "pairSeparator": separator,
        "specialTokens": sorted(special, key=pieces.index),
    }
    if charsmap:
        settings["normalization"] = "normalization.bin"
    return settings, pieces, scores, charsmap


def read_template(processor):
    """The token of the start of a sequence, the token of its end and the tokens between the texts of a pair."""
    kind = processor.get("type")
    if kind == "Sequence":
        for item in processor.get("processors") or []:
            if item.get("type") in ("TemplateProcessing", "RobertaProcessing", "BertProcessing"):
                return read_template(item)
        raise SystemExit("The post-processor of the tokenizer puts no special tokens around a text.")
    if kind == "RobertaProcessing":
        return processor["cls"][0], processor["sep"][0], [processor["sep"][0], processor["sep"][0]]
    if kind == "BertProcessing":
        return processor["cls"][0], processor["sep"][0], [processor["sep"][0]]
    if kind != "TemplateProcessing":
        raise SystemExit("The post-processor '%s' of the tokenizer is not supported." % kind)

    def names(template):
        return [("token", item["SpecialToken"]["id"]) if "SpecialToken" in item else ("text", item["Sequence"]["id"])
                for item in template]

    single = names(processor.get("single") or [])
    if len(single) != 3 or [kind for kind, _ in single] != ["token", "text", "token"]:
        raise SystemExit("The post-processor does not put a text between two special tokens.")
    start, end = single[0][1], single[2][1]
    pair = names(processor.get("pair") or [])
    texts = [i for i, (kind, _) in enumerate(pair) if kind == "text"]
    if len(texts) != 2 or texts[0] != 1 or texts[1] != len(pair) - 2 or pair[0][1] != start or pair[-1][1] != end:
        raise SystemExit("The post-processor does not make a pair as: start, text, separator, text, end.")
    separator = [token for _, token in pair[2:texts[1]]]
    if not separator:
        raise SystemExit("The post-processor puts no token between the texts of a pair.")
    return start, end, separator


class UnigramRules:
    """The rules by which GroupDocs.Search divides a text into the tokens of a Unigram model: the same as of the
    SentencePiece library. They are run here to compare with the tokenizer of Hugging Face."""

    def __init__(self, settings, pieces, scores, charsmap):
        self.units = None
        if charsmap:
            size = struct.unpack_from("<I", charsmap, 0)[0]
            self.units = struct.unpack_from("<%dI" % (size // 4), charsmap, 4)
            self.replacements = charsmap[4 + size:]
        self.add_dummy_prefix = settings["addDummyPrefix"]
        self.remove_extra_whitespaces = settings["removeExtraWhitespaces"]
        self.scores = [np.float32(score) for score in scores]
        self.unknown_id = pieces.index(settings["unknownToken"])
        special = set(settings["specialTokens"]) | set(settings["pairSeparator"])
        self.trie = {}
        least = None
        for i, piece in enumerate(pieces):
            if piece in special:
                continue
            if least is None or self.scores[i] < least:
                least = self.scores[i]
            node = self.trie
            for b in piece.encode("utf-8"):
                node = node.setdefault(b, {})
            node.setdefault(-1, i)
        self.unknown_score = np.float32((least if least is not None else np.float32(0)) - UNKNOWN_PENALTY)

    def prefix(self, data, pos):
        longest = 0
        value = 0
        if self.units is not None:
            units = self.units
            node = (units[0] >> 10) << ((units[0] & (1 << 9)) >> 6)
            for i in range(pos, len(data)):
                c = data[i]
                node ^= c
                if node >= len(units):
                    break
                unit = units[node]
                if (unit & ((1 << 31) | 0xFF)) != c:
                    break
                node ^= (unit >> 10) << ((unit & (1 << 9)) >> 6)
                if (unit >> 8) & 1:
                    if node >= len(units) or (units[node] & ((1 << 31) - 1)) >= len(self.replacements):
                        break
                    longest = i + 1 - pos
                    value = units[node] & ((1 << 31) - 1)
        if longest == 0:
            c = data[pos]
            length = 1 if c < 0xC0 else 2 if c < 0xE0 else 3 if c < 0xF0 else 4
            return data[pos:pos + length], min(length, len(data) - pos)
        end = self.replacements.find(b"\x00", value)
        return self.replacements[value:end if end >= 0 else len(self.replacements)], longest

    def normalize(self, text):
        data = text.encode("utf-8", errors="replace")
        mark = SPACE.encode("utf-8")
        pos = 0
        size = len(data)
        if self.remove_extra_whitespaces:
            while pos < size:
                piece, length = self.prefix(data, pos)
                if piece != b" ":
                    break
                pos += length
        if pos == size:
            return b""
        out = bytearray()
        if self.add_dummy_prefix:
            out += mark
        after_space = self.remove_extra_whitespaces
        while pos < size:
            piece, length = self.prefix(data, pos)
            start = 0
            while after_space and start < len(piece) and piece[start] == 0x20:
                start += 1
            if start < len(piece):
                for b in piece[start:]:
                    if b == 0x20:
                        out += mark
                    else:
                        out.append(b)
                after_space = piece.endswith(b" ")
            pos += length
            if not self.remove_extra_whitespaces:
                after_space = False
        if self.remove_extra_whitespaces:
            while out.endswith(mark):
                del out[len(out) - len(mark):]
        return bytes(out)

    def encode(self, text):
        data = self.normalize(text)
        size = len(data)
        if size == 0:
            return []
        best_score = [np.float32(0)] * (size + 1)
        best_start = [-1] * (size + 1)
        best_id = [-1] * (size + 1)
        start = 0
        while start < size:
            before = best_score[start]
            c = data[start]
            length = min(1 if c < 0xC0 else 2 if c < 0xE0 else 3 if c < 0xF0 else 4, size - start)
            has_character = False
            node = self.trie
            end = start
            while end < size:
                node = node.get(data[end])
                if node is None:
                    break
                end += 1
                piece = node.get(-1)
                if piece is not None:
                    candidate = np.float32(self.scores[piece] + before)
                    if best_start[end] < 0 or candidate > best_score[end]:
                        best_score[end], best_start[end], best_id[end] = candidate, start, piece
                    if end - start == length:
                        has_character = True
            if not has_character:
                end = start + length
                candidate = np.float32(self.unknown_score + before)
                if best_start[end] < 0 or candidate > best_score[end]:
                    best_score[end], best_start[end], best_id[end] = candidate, start, self.unknown_id
            start += length
        ids = []
        end = size
        while end > 0:
            ids.append(best_id[end])
            end = best_start[end]
        ids.reverse()
        merged = []
        for token in ids:
            if token != self.unknown_id or not merged or merged[-1] != self.unknown_id:
                merged.append(token)
        return merged


def reduce_sum(nodes, opset, data, axis, output):
    if opset >= 13:
        nodes.append(helper.make_node("ReduceSum", [data, "gds_axis_%d" % axis], [output], keepdims=0))
    else:
        nodes.append(helper.make_node("ReduceSum", [data], [output], axes=[axis], keepdims=0))


def complete_network(source_path, role, pooling, normalize):
    """Loads the network without its weights and completes it, so that it returns one row for a text."""
    model = onnx.load(source_path, load_external_data=False)
    graph = model.graph
    opset = max(item.version for item in model.opset_import if item.domain in ("", "ai.onnx"))
    if opset < 11:
        raise SystemExit("The network has the operator set %d; 11 or later is required." % opset)
    initializers = set(item.name for item in graph.initializer)
    inputs = [item.name for item in graph.input if item.name not in initializers]
    for name in ("input_ids", "attention_mask"):
        if name not in inputs:
            raise SystemExit("The network has no input '%s'. Its inputs: %s." % (name, ", ".join(inputs)))
    extra = [name for name in inputs if name not in ("input_ids", "attention_mask", "token_type_ids")]
    if extra:
        raise SystemExit("The network has the inputs that are not supported: %s." % ", ".join(extra))
    outputs = {item.name: item for item in graph.output}
    result = OUTPUT_NAME[role]
    nodes = []
    constants = []
    if role == "Reranker":
        if "logits" not in outputs:
            raise SystemExit("The network has no output 'logits'. Its outputs: %s." % ", ".join(outputs))
        constants.append(helper.make_tensor("gds_pair_shape", TensorProto.INT64, [2], [-1, 1]))
        nodes.append(helper.make_node("Reshape", ["logits", "gds_pair_shape"], [result]))
        source = "logits"
    else:
        source = None
        for name in ("sentence_embedding", "last_hidden_state", "token_embeddings"):
            if name in outputs:
                source = name
                break
        if source is None:
            raise SystemExit("The network has none of the outputs 'sentence_embedding', 'last_hidden_state' and "
                             "'token_embeddings'. Its outputs: %s." % ", ".join(outputs))
        pooled = source
        if source != "sentence_embedding":
            if pooling == "cls":
                constants.append(helper.make_tensor("gds_first", TensorProto.INT64, [], [0]))
                nodes.append(helper.make_node("Gather", [source, "gds_first"], ["gds_pooled"], axis=1))
            elif pooling == "mean":
                constants.append(helper.make_tensor("gds_axis_1", TensorProto.INT64, [1], [1]))
                constants.append(helper.make_tensor("gds_axis_2", TensorProto.INT64, [1], [2]))
                constants.append(helper.make_tensor("gds_one", TensorProto.FLOAT, [], [1.0]))
                nodes.append(helper.make_node("Cast", ["attention_mask"], ["gds_mask"], to=TensorProto.FLOAT))
                if opset >= 13:
                    nodes.append(helper.make_node("Unsqueeze", ["gds_mask", "gds_axis_2"], ["gds_mask3"]))
                else:
                    nodes.append(helper.make_node("Unsqueeze", ["gds_mask"], ["gds_mask3"], axes=[2]))
                nodes.append(helper.make_node("Mul", [source, "gds_mask3"], ["gds_masked"]))
                reduce_sum(nodes, opset, "gds_masked", 1, "gds_sum")
                reduce_sum(nodes, opset, "gds_mask3", 1, "gds_count")
                nodes.append(helper.make_node("Max", ["gds_count", "gds_one"], ["gds_count1"]))
                nodes.append(helper.make_node("Div", ["gds_sum", "gds_count1"], ["gds_pooled"]))
            else:
                raise SystemExit("The network gives the states of the tokens: say how to pool them, --pooling cls "
                                 "or --pooling mean.")
            pooled = "gds_pooled"
        if normalize:
            nodes.append(helper.make_node("LpNormalization", [pooled], [result], axis=1, p=2))
        else:
            nodes.append(helper.make_node("Identity", [pooled], [result]))

    graph.initializer.extend(constants)
    graph.node.extend(nodes)
    del graph.output[:]
    graph.output.append(helper.make_tensor_value_info(result, TensorProto.FLOAT, ["batch", None]))
    return model, inputs, source


def external_files(model):
    """The names of the files that keep the weights of the network apart."""
    names = []
    for item in model.graph.initializer:
        if item.data_location == TensorProto.EXTERNAL:
            for entry in item.external_data:
                if entry.key == "location" and entry.value not in names:
                    names.append(entry.value)
    return names


def encode_reference(tokenizer, texts, pairs, max_tokens):
    """The tokens of Hugging Face for the texts, with the special tokens, cut to the limit of the network."""
    tokenizer.no_padding()
    tokenizer.enable_truncation(max_length=max_tokens)
    if pairs:
        encodings = [tokenizer.encode(query, passage) for query, passage in texts]
    else:
        encodings = [tokenizer.encode(text) for text in texts]
    return [list(item.ids) for item in encodings], [list(item.type_ids) for item in encodings]


def encode_own(settings, own, pieces, texts, pairs, max_tokens):
    """The tokens that the rules of GroupDocs.Search give for the texts."""
    start = pieces.index(settings["startToken"])
    end = pieces.index(settings["endToken"])
    separator = [pieces.index(token) for token in settings["pairSeparator"]]
    result = []
    for text in texts:
        if not pairs:
            result.append([start] + own(text)[:max_tokens - 2] + [end])
            continue
        limit = max_tokens - 2 - len(separator)
        query = own(text[0])[:limit]
        passage = own(text[1])[:limit]
        if len(query) + len(passage) > limit:
            # Tokens are removed from the longer text. Of two texts that both lose tokens, the longer one keeps
            # the odd token, and so does the passage if the texts are equal
            half = limit // 2
            if len(query) <= half:
                passage = passage[:limit - len(query)]
            elif len(passage) <= half:
                query = query[:limit - len(passage)]
            elif len(query) > len(passage):
                passage = passage[:half]
                query = query[:limit - half]
            else:
                query = query[:half]
                passage = passage[:limit - half]
        result.append([start] + query + separator + passage + [end])
    return result


def make_text(tokenizer, token_count):
    """A text of the sample sentences that has at least the given number of tokens."""
    tokenizer.no_truncation()
    parts = []
    while True:
        parts.append(SAMPLES[len(parts) % 7])
        text = " ".join(parts)
        if len(tokenizer.encode(text, add_special_tokens=False).ids) >= token_count:
            return text


def run(session, ids, types, names, padding_id):
    """Runs a network for sequences of tokens one by one, so that the padding does not take part."""
    rows = []
    for sequence, kinds in zip(ids, types):
        feed = {"input_ids": np.array([sequence], dtype=np.int64),
                "attention_mask": np.ones((1, len(sequence)), dtype=np.int64)}
        if "token_type_ids" in names:
            feed["token_type_ids"] = np.array([kinds], dtype=np.int64)
        rows.append(session.run(None, feed)[0])
    return rows


def pool(states, source, role, pooling, normalize):
    if role == "Reranker":
        return states.reshape(-1)[:1].astype(np.float32)
    vector = states[0]
    if source != "sentence_embedding":
        vector = vector[0] if pooling == "cls" else vector.mean(axis=0)
    if normalize:
        vector = vector / max(float(np.linalg.norm(vector)), 1e-12)
    return vector.astype(np.float32)


def notice(arguments, changes):
    return "\n".join([
        "Model: %s" % arguments.id,
        "Source: %s" % arguments.source,
        "License: %s" % arguments.license,
        "",
        "This folder is the model prepared for GroupDocs.Search. Changes made to the files of the source:",
    ] + changes + [
        "The model was not trained, and the weights of its network were not changed.",
        "",
        "The model is a work of its authors and is used under its own license.",
        "",
    ])


def main():
    parser = argparse.ArgumentParser(description="Builds the folder of a dense model for GroupDocs.Search.")
    parser.add_argument("--model", required=True, help="the folder of the model of Hugging Face")
    parser.add_argument("--onnx", default=None, help="the network in the ONNX format")
    parser.add_argument("--output", default=None, help="the folder of the result")
    parser.add_argument("--role", default=None, choices=sorted(OUTPUT_NAME), help="the role of the model")
    parser.add_argument("--pooling", default=None, choices=["cls", "mean"], help="how the states of the tokens "
                        "become the vector of a text")
    parser.add_argument("--no-normalize", action="store_true", help="do not bring the vectors to the length 1")
    parser.add_argument("--query-prefix", default="", help="the text that the model expects before a query")
    parser.add_argument("--document-prefix", default="", help="the text that the model expects before a document")
    parser.add_argument("--max-tokens", type=int, default=0, help="the greatest number of the tokens of a sequence")
    parser.add_argument("--id", default=None, help="the identifier of the model")
    parser.add_argument("--version", default="1.0.0", help="the version of the model")
    parser.add_argument("--license", default=None, help="the identifier of the license of the model")
    parser.add_argument("--source", default=None, help="the address of the source of the model")
    arguments = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    import onnxruntime
    from tokenizers import Tokenizer

    here = os.path.dirname(os.path.abspath(__file__))
    model_folder = os.path.abspath(arguments.model)
    name = os.path.basename(model_folder.rstrip("/\\"))
    arguments.id = arguments.id or name
    if arguments.license is None:
        raise SystemExit("Give the identifier of the license of the model: --license, for example, --license MIT.")
    arguments.source = arguments.source or "https://huggingface.co/models?search=" + name
    source_path = os.path.abspath(arguments.onnx or os.path.join(model_folder, "onnx", "model.onnx"))
    if not os.path.isfile(source_path):
        raise SystemExit("The network is not found: %s. Give its file: --onnx." % source_path)
    folder = os.path.abspath(arguments.output or os.path.join(here, "packages", arguments.id))

    # The tokenizer
    tokenizer_path = os.path.join(model_folder, "tokenizer.json")
    description = read_json(tokenizer_path)
    kind = description["model"].get("type")
    report = []
    if kind == "Unigram":
        settings, pieces, scores, charsmap = read_unigram(description)
        rules = UnigramRules(settings, pieces, scores, charsmap)
        own = rules.encode
        limit = int((description.get("truncation") or {}).get("max_length") or 0)
    elif kind == "WordPiece":
        settings, pieces, limit = read_tokenizer(model_folder)
        start, end, separator = read_template(description.get("post_processor") or {})
        settings["pairSeparator"] = separator
        own = None
    else:
        raise SystemExit("The tokenizer of the model is %s; WordPiece and Unigram are supported." % kind)

    # The network
    probe = onnx.load(source_path, load_external_data=False)
    outputs = [item.name for item in probe.graph.output]
    role = arguments.role or ("Reranker" if "logits" in outputs else "PassageVectors")
    pooling = arguments.pooling
    if role == "PassageVectors" and pooling is None:
        pooling_path = os.path.join(model_folder, "1_Pooling", "config.json")
        if os.path.isfile(pooling_path):
            modes = read_json(pooling_path)
            pooling = "cls" if modes.get("pooling_mode_cls_token") else \
                "mean" if modes.get("pooling_mode_mean_tokens") else None
    normalize = not arguments.no_normalize
    model, input_names, source = complete_network(source_path, role, pooling, normalize)
    max_tokens = arguments.max_tokens or limit
    if not max_tokens:
        config_path = os.path.join(model_folder, "tokenizer_config.json")
        if os.path.isfile(config_path):
            length = read_json(config_path).get("model_max_length") or 0
            max_tokens = int(length) if 8 <= length <= 32768 else 0
    if not max_tokens:
        raise SystemExit("Give the greatest number of the tokens that the network accepts: --max-tokens.")
    if not 8 <= max_tokens <= 32768:
        raise SystemExit("--max-tokens must be from 8 to 32768.")

    prepare_output_folder(folder)
    names = []
    if kind == "Unigram":
        with open(os.path.join(folder, "vocabulary.tsv"), "w", encoding="utf-8", newline="\n") as f:
            for piece, score in zip(pieces, scores):
                f.write("%.9g\t%s\n" % (score, escape_piece(piece)))
        names.append("vocabulary.tsv")
        if charsmap:
            with open(os.path.join(folder, "normalization.bin"), "wb") as f:
                f.write(charsmap)
            names.append("normalization.bin")
    else:
        write_text(os.path.join(folder, "vocab.txt"), "".join(token + "\n" for token in pieces))
        names.append("vocab.txt")

    onnx.save(model, os.path.join(folder, "model.onnx"))
    names.append("model.onnx")
    for item in external_files(model):
        shutil.copyfile(os.path.join(os.path.dirname(source_path), item), os.path.join(folder, item))
        names.append(item)

    # The check and the samples of the self-test
    tokenizer = Tokenizer.from_file(tokenizer_path)
    long_text = " ".join(SAMPLES[:7] * (max_tokens // 40 + 2))
    if role == "Reranker":
        # Two texts that both lose tokens: each is longer than a half of what the network accepts and shorter
        # than the whole. A pair of two texts that are each longer than the whole is not a sample: which of them
        # keeps the odd token depends on their full lengths, which the library does not count
        middle = make_text(tokenizer, max_tokens * 11 // 20)
        longer = make_text(tokenizer, max_tokens * 15 // 20)
        texts = [(QUERY, sample) for sample in SAMPLES] + [(QUERY, long_text), (long_text, SAMPLES[1])] + \
            [(middle, longer), (longer, middle), (middle, middle)]
        purposes = None
    else:
        texts = SAMPLES + [long_text]
        purposes = ["Document"] * len(texts) + ["Query"] * 3
        texts = [arguments.document_prefix + text for text in texts] + \
            [arguments.query_prefix + text for text in (QUERY, SAMPLES[2], SAMPLES[3])]
    pairs = role == "Reranker"
    ids, types = encode_reference(tokenizer, texts, pairs, max_tokens)
    if own is not None:
        different = 0
        for text, expected, actual in zip(texts, ids, encode_own(settings, own, pieces, texts, pairs, max_tokens)):
            if expected != actual:
                different += 1
                print("The tokens differ for the text: %r" % (text,))
                print("    Hugging Face:     %s" % expected[:40])
                print("    GroupDocs.Search: %s" % actual[:40])
        report.append("Tokens of %d sample texts: %d differ from the tokens of Hugging Face."
                      % (len(texts), different))
        if different:
            raise SystemExit("The tokenizer of the model is not divided as GroupDocs.Search divides it.")

    padding_id = pieces.index(settings["paddingToken"])
    source_session = onnxruntime.InferenceSession(source_path, providers=["CPUExecutionProvider"])
    source_names = [item.name for item in source_session.get_inputs()]
    expected = []
    for sequence, kinds in zip(ids, types):
        feed = {"input_ids": np.array([sequence], dtype=np.int64),
                "attention_mask": np.ones((1, len(sequence)), dtype=np.int64)}
        if "token_type_ids" in source_names:
            feed["token_type_ids"] = np.array([kinds], dtype=np.int64)
        states = source_session.run([source], feed)[0]
        expected.append(pool(states, source, role, pooling, normalize))
    del source_session
    session = onnxruntime.InferenceSession(os.path.join(folder, "model.onnx"), providers=["CPUExecutionProvider"])
    greatest = 0.0
    for row, values in zip(run(session, ids, types, input_names, padding_id), expected):
        greatest = max(greatest, float(np.abs(row.reshape(-1) - values).max()))

    # A batch with padding gives the same rows
    order = sorted(range(len(ids)), key=lambda i: len(ids[i]))[:4]
    width = max(len(ids[i]) for i in order)
    feed = {"input_ids": np.array([ids[i] + [padding_id] * (width - len(ids[i])) for i in order], dtype=np.int64),
            "attention_mask": np.array([[1] * len(ids[i]) + [0] * (width - len(ids[i])) for i in order],
                                       dtype=np.int64)}
    if "token_type_ids" in input_names:
        feed["token_type_ids"] = np.array([types[i] + [0] * (width - len(types[i])) for i in order], dtype=np.int64)
    batch = session.run(None, feed)[0]
    padded = max(float(np.abs(batch[n].reshape(-1) - expected[i]).max()) for n, i in enumerate(order))
    output_size = int(batch.shape[1])
    report.append("Completed network against the source network: the greatest difference %.2g alone, %.2g in "
                  "a batch with padding." % (greatest, padded))
    if greatest > 1e-4 or padded > 1e-3:
        raise SystemExit("The completed network does not give what the source network gives.")

    selftest = {"role": role, "maxTokenCount": max_tokens, "items": []}
    for i, text in enumerate(texts):
        item = {"tokenCount": len(ids[i]), "values": [round(float(value), 7) for value in expected[i]]}
        if pairs:
            item["query"], item["passage"] = text
        else:
            prefix = arguments.query_prefix if purposes[i] == "Query" else arguments.document_prefix
            item["purpose"] = purposes[i]
            item["text"] = text[len(prefix):]
        selftest["items"].append(item)
    write_text(os.path.join(folder, "selftest.json"), json.dumps(selftest, ensure_ascii=False, indent=1) + "\n")
    names.append("selftest.json")

    changes = ["- the vocabulary of the tokenizer was written to a text file" +
               (" and the table of the normalization to a binary file;" if kind == "Unigram" else ";")]
    if role == "Reranker":
        changes.append("- the output of the network was reshaped to one number for a pair of texts.")
    elif source == "sentence_embedding":
        changes.append("- the output of the network was " + ("brought to the length 1." if normalize else "kept."))
    else:
        changes.append("- the pooling of the states of the tokens (%s)%s was added to the network."
                       % (pooling, " and the normalization of the vector" if normalize else ""))
    write_text(os.path.join(folder, "NOTICE.txt"), notice(arguments, changes))
    names.append("NOTICE.txt")
    for license_file in LICENSE_FILES:
        path = os.path.join(model_folder, license_file)
        if os.path.isfile(path) and license_file not in names:
            shutil.copyfile(path, os.path.join(folder, license_file))
            names.append(license_file)

    network = {
        "format": "onnx",
        "file": "model.onnx",
        "tokenInput": "input_ids",
        "maskInput": "attention_mask",
        "output": OUTPUT_NAME[role],
        "outputSize": output_size,
        "maxTokenCount": max_tokens,
    }
    if "token_type_ids" in input_names:
        network["segmentInput"] = "token_type_ids"
    result = {
        "format": FORMAT,
        "id": arguments.id,
        "version": arguments.version,
        "role": role,
        "license": arguments.license,
        "source": arguments.source,
        "tokenizer": settings,
        "network": network,
    }
    if role == "PassageVectors":
        result["passageVectors"] = {"queryPrefix": arguments.query_prefix, "documentPrefix": arguments.document_prefix}
        result["network"]["pooling"] = "none" if source == "sentence_embedding" else pooling
        result["network"]["normalized"] = normalize
    result["files"] = [{"name": item, "size": os.path.getsize(os.path.join(folder, item)),
                        "sha256": sha256(os.path.join(folder, item))} for item in names]
    write_text(os.path.join(folder, "model.json"), json.dumps(result, ensure_ascii=False, indent=2) + "\n")

    output = "a score for a pair" if pairs else "a vector of %d values for a text" % output_size
    report.insert(0, "Model %s %s, the role %s, the tokenizer %s (%d tokens), %s, up to %d tokens."
                  % (arguments.id, arguments.version, role, kind, len(pieces), output, max_tokens))
    report.append("Folder: %s" % folder)
    for item in result["files"]:
        report.append("    %-22s %12d  %s" % (item["name"], item["size"], item["sha256"][:16]))
    text = "\n".join(report) + "\n"
    print(text)
    write_text(folder.rstrip("/\\") + ".build_report.txt", text)


if __name__ == "__main__":
    main()

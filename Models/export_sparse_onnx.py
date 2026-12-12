"""Exports the document encoder of a neural sparse model (BERT with a masked language model head) to ONNX.

The exported model takes the tokens of passages and gives the weights of the tokens of the vocabulary:

    input_ids       int64    [batch, tokens]       the identifiers of the tokens, with [CLS] and [SEP]
    attention_mask  int64    [batch, tokens]       1 for a token, 0 for padding
    weights         float32  [batch, vocabulary]   log(1 + relu(max over the tokens of the logits))

The graph is built directly from the weights of the model, so PyTorch is not needed. GroupDocs.Search divides the
text into tokens itself and sets the weights of the special tokens to zero.

Usage:
    pip install numpy onnx onnxruntime safetensors tokenizers
    python export_sparse_onnx.py [--model FOLDER] [--output FOLDER] [--int8] [--check-torch]

By default the model is read from "hf/opensearch-neural-sparse-encoding-multilingual-v1" next to this script and
the result is written to "onnx/opensearch-neural-sparse-encoding-multilingual-v1". The report of the export is
printed and saved to "export_report.txt" in the output folder.

--int8 also writes "model.int8.onnx", the model with matrices of 8 bits, which is four times smaller and faster on
a processor and gives weights of the tokens that differ a little; the report shows the difference on texts that
take no part in the choice of the parameters:
    - the matrices of the layers are quantized, every row with a scale of its own; a weight takes 7 of the 8 bits,
      so that the sums of a processor without VNNI instructions do not saturate;
    - the input and the output share one quantized matrix of the word embeddings;
    - the inputs of the multiplications are quantized in every run by their range; after the activation function,
      where the ranges of the tokens of a passage differ tens of times, every token has its own range;
    - the few channels of an input that have the greatest ranges are multiplied without quantization: they are found
      on the calibration texts of this script, which are run through the exported model;
    - the decoder finds the tokens of the vocabulary with the greatest logits in whole numbers and computes their
      logits again from the input that is not quantized.

--check-torch compares the exported model with the model run by PyTorch (pip install torch transformers).
"""
import argparse
import hashlib
import json
import math
import os
import sys
import time

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

OPSET = 17
MASK_VALUE = -10000.0

# The greatest absolute value of a quantized weight: 7 bits, so that the sum of two products of an unsigned byte and
# a weight fits 16 bits and the instructions of a processor without VNNI do not saturate
WEIGHT_LIMIT = 63
# The greatest absolute value of a quantized number of an input whose range is symmetric
INPUT_LIMIT = 127
# The number of the channels of an input that are multiplied without quantization
EXACT_CHANNELS = 4
# The number of the tokens of the vocabulary whose logits the decoder computes again from the input that is not
# quantized: the tokens with the greatest logits of the quantized pass
DECODER_CANDIDATES = 1024
SAMPLES = [
    "Currently New York is rainy.",
    "The supply agreement is concluded between the seller and the buyer for three years.",
    "Договор поставки заключён между продавцом и покупателем на три года.",
    "Der Liefervertrag wird zwischen Verkäufer und Käufer für drei Jahre geschlossen.",
]

# The texts of the calibration of the quantized model, written for this script: (language, text). The channels of
# the inputs that are multiplied without quantization and the middles of the ranges are found on these texts
CALIBRATION = [
    ("en", "The supplier shall deliver the goods to the warehouse of the buyer within ten business days after the "
           "purchase order is confirmed. The risk of loss passes to the buyer upon delivery."),
    ("en", "Our quarterly revenue grew by twelve percent, driven mainly by subscription renewals and by the launch of "
           "the mobile application in three new markets."),
    ("en", "To install the update, download the package, close all running applications and follow the steps of the "
           "setup wizard. Restart the computer when the installation is finished."),
    ("en", "The patient was advised to take one tablet twice a day after meals and to return for a follow-up visit "
           "in two weeks."),
    ("en", "Meeting notes: the team agreed to move the release date to the end of March and to hire two more "
           "testers. Anna will prepare the budget by Friday."),
    ("en", "How do I export a report to PDF? Open the report, choose File, then Export, and select the PDF format."),
    ("ru", "Арендатор обязан вносить арендную плату не позднее десятого числа каждого месяца. За просрочку платежа "
           "начисляется пеня в размере одной десятой процента за каждый день."),
    ("ru", "Выручка компании за третий квартал выросла на двенадцать процентов благодаря продлению подписок и "
           "запуску мобильного приложения."),
    ("ru", "Чтобы установить обновление, скачайте пакет, закройте все программы и следуйте указаниям мастера "
           "установки. После завершения перезагрузите компьютер."),
    ("ru", "Протокол совещания: решили перенести выпуск версии на конец марта и принять на работу двух "
           "тестировщиков. Анна подготовит смету к пятнице."),
    ("ru", "Работник имеет право расторгнуть трудовой договор, предупредив об этом работодателя в письменной форме "
           "не позднее чем за две недели."),
    ("ru", "Приём заявок на участие в конкурсе заканчивается первого июня. Результаты будут опубликованы на сайте "
           "университета."),
    ("de", "Der Auftragnehmer verpflichtet sich, die Software bis zum vereinbarten Termin zu liefern. Bei Verzug "
           "kann der Auftraggeber eine Vertragsstrafe verlangen."),
    ("de", "Bitte senden Sie uns die unterschriebene Vollmacht und eine Kopie Ihres Ausweises bis Ende des Monats "
           "zu."),
    ("de", "Die Sitzung des Vorstands findet am Dienstag um zehn Uhr im großen Konferenzraum statt. Die "
           "Tagesordnung liegt bei."),
    ("fr", "Le locataire doit payer le loyer avant le cinq de chaque mois. En cas de retard, des intérêts sont dus "
           "sans mise en demeure."),
    ("fr", "Pour réinitialiser votre mot de passe, cliquez sur le lien envoyé à votre adresse électronique et "
           "choisissez un nouveau mot de passe."),
    ("fr", "Le chiffre d'affaires du groupe a progressé de huit pour cent au premier semestre grâce aux ventes en "
           "ligne."),
    ("es", "El contrato de arrendamiento tendrá una duración de dos años y se renovará automáticamente salvo aviso "
           "en contrario de alguna de las partes."),
    ("es", "Para instalar la actualización, descargue el paquete y siga las instrucciones del asistente. Reinicie "
           "el equipo al terminar."),
    ("es", "La reunión del consejo se celebrará el martes a las diez de la mañana en la sala principal."),
    ("it", "Il fornitore si impegna a consegnare la merce entro trenta giorni dalla data dell'ordine. Il pagamento "
           "avviene tramite bonifico bancario."),
    ("it", "Per reimpostare la password, apri la pagina di accesso e seleziona il collegamento per il recupero."),
    ("pt", "O contrato de trabalho pode ser rescindido por qualquer das partes mediante aviso prévio de trinta "
           "dias."),
    ("pt", "A fatura deve ser paga no prazo de trinta dias a contar da data de emissão."),
    ("nl", "De huurder betaalt de huur vóór de eerste dag van elke maand. De borg wordt na afloop van de huur "
           "terugbetaald."),
    ("pl", "Wykonawca zobowiązuje się dostarczyć towar w terminie czternastu dni od dnia zawarcia umowy. Zapłata "
           "nastąpi przelewem na rachunek bankowy."),
    ("pl", "Aby zresetować hasło, otwórz stronę logowania i kliknij odnośnik przypominania hasła."),
    ("uk", "Орендар зобов'язаний сплачувати орендну плату до десятого числа кожного місяця. Договір діє протягом "
           "одного року."),
    ("cs", "Dodavatel se zavazuje dodat zboží do třiceti dnů od podpisu smlouvy. Faktura je splatná do čtrnácti "
           "dnů."),
    ("sv", "Hyresgästen ska betala hyran senast den sista vardagen före varje månads början. Avtalet gäller i två "
           "år."),
    ("tr", "Kiracı, kira bedelini her ayın beşinci gününe kadar ödemekle yükümlüdür. Sözleşme bir yıl süreyle "
           "geçerlidir."),
    ("tr", "Parolanızı sıfırlamak için giriş sayfasını açın ve parolamı unuttum bağlantısına tıklayın."),
    ("ar", "يلتزم المورد بتسليم البضاعة خلال ثلاثين يوما من تاريخ توقيع العقد، ويتم الدفع عن طريق التحويل المصرفي."),
    ("ar", "لإعادة تعيين كلمة المرور، افتح صفحة تسجيل الدخول واضغط على رابط نسيت كلمة المرور."),
    ("he", "השוכר מתחייב לשלם את דמי השכירות עד החמישי בכל חודש. ההסכם יהיה בתוקף למשך שנה אחת."),
    ("hi", "किरायेदार हर महीने की पाँच तारीख तक किराया चुकाएगा। यह अनुबंध एक वर्ष के लिए मान्य है।"),
    ("zh", "供应商应在合同签订后三十日内交付货物。买方应在收到发票后十五日内付款。"),
    ("zh", "如需重置密码，请打开登录页面并点击忘记密码链接，系统会向您的邮箱发送一封邮件。"),
    ("ja", "供給者は契約締結後三十日以内に商品を納入するものとします。支払いは銀行振込で行います。"),
    ("ja", "パスワードを再設定するには、ログイン画面を開き、パスワードをお忘れの方のリンクを選択してください。"),
    ("ko", "공급자는 계약 체결 후 삼십 일 이내에 물품을 인도하여야 한다. 대금은 계좌 이체로 지급한다."),
    ("vi", "Bên bán có trách nhiệm giao hàng trong vòng ba mươi ngày kể từ ngày ký hợp đồng. Thanh toán bằng chuyển "
           "khoản ngân hàng."),
    ("id", "Penyewa wajib membayar uang sewa paling lambat tanggal lima setiap bulan. Perjanjian ini berlaku selama "
           "satu tahun."),
    ("th", "ผู้เช่าต้องชำระค่าเช่าภายในวันที่ห้าของทุกเดือน สัญญานี้มีผลบังคับใช้เป็นเวลาหนึ่งปี"),
    ("el", "Ο μισθωτής υποχρεούται να καταβάλλει το μίσθωμα έως την πέμπτη ημέρα κάθε μήνα. Η σύμβαση ισχύει για "
           "ένα έτος."),
    ("mix", "Invoice No. 2024-0317, total 1,250.00 EUR, VAT 19%, due date 15.04.2024. Contact: billing@example.com, "
            "phone +49 30 1234567."),
    ("mix", "Version 3.2.1 fixes the error 0x80070005 in module net_io.dll; see ticket SUP-4821 and section 4.3 of "
            "the manual."),
]

# The texts that take no part in the calibration: they show how the quantized model works on other texts and
# languages
HELD_OUT = [
    ("en", "The warranty covers defects in materials and workmanship for two years from the date of purchase. It "
           "does not cover damage caused by misuse."),
    ("en", "Shareholders approved the merger at the annual general meeting. The transaction is expected to close "
           "in the fourth quarter."),
    ("en", "Store the vaccine in a refrigerator between two and eight degrees. Do not freeze it and protect it "
           "from light."),
    ("ru", "Гарантия распространяется на дефекты материалов и сборки в течение двух лет со дня покупки и не "
           "покрывает повреждения из-за неправильной эксплуатации."),
    ("ru", "Акционеры одобрили слияние на годовом общем собрании. Сделку планируется закрыть в четвёртом квартале."),
    ("ru", "Заявление на отпуск подаётся руководителю не позднее чем за две недели до его начала."),
    ("de", "Die Garantie gilt zwei Jahre ab Kaufdatum und umfasst Material- und Verarbeitungsfehler."),
    ("fr", "La garantie couvre les défauts de fabrication pendant deux ans à compter de la date d'achat."),
    ("es", "La garantía cubre los defectos de fabricación durante dos años a partir de la fecha de compra."),
    ("it", "La garanzia copre i difetti di fabbricazione per due anni dalla data di acquisto."),
    ("pt", "A garantia cobre defeitos de fabrico durante dois anos a contar da data de compra."),
    ("nl", "De garantie dekt fabricagefouten gedurende twee jaar na de aankoopdatum."),
    ("pl", "Gwarancja obejmuje wady produkcyjne przez dwa lata od daty zakupu."),
    ("uk", "Гарантія поширюється на виробничі дефекти протягом двох років від дня придбання."),
    ("ro", "Garanția acoperă defectele de fabricație timp de doi ani de la data cumpărării."),
    ("hu", "A jótállás a vásárlás napjától számított két évig érvényes a gyártási hibákra."),
    ("fi", "Takuu kattaa valmistusvirheet kahden vuoden ajan ostopäivästä."),
    ("da", "Garantien dækker fabrikationsfejl i to år fra købsdatoen."),
    ("bg", "Гаранцията покрива производствени дефекти в продължение на две години от датата на покупката."),
    ("tr", "Garanti, satın alma tarihinden itibaren iki yıl boyunca üretim hatalarını kapsar."),
    ("ar", "يغطي الضمان عيوب التصنيع لمدة سنتين من تاريخ الشراء."),
    ("fa", "گارانتی به مدت دو سال از تاریخ خرید، نقص‌های ساخت را پوشش می‌دهد."),
    ("hi", "वारंटी खरीद की तारीख से दो साल तक निर्माण दोषों को कवर करती है।"),
    ("zh", "保修期自购买之日起两年，涵盖制造缺陷，但不包括因使用不当造成的损坏。"),
    ("ja", "保証期間は購入日から二年間で、製造上の欠陥を対象とします。"),
    ("ko", "보증 기간은 구입일로부터 이 년이며 제조상의 결함에 적용됩니다."),
    ("vi", "Bảo hành có hiệu lực hai năm kể từ ngày mua và áp dụng cho các lỗi sản xuất."),
    ("mix", "Order #48213: 3 x SSD 1TB NVMe, 2 x RAM 16GB DDR5; subtotal $529.97, shipping $12.50, ETA 2-4 days."),
]


class Report:
    def __init__(self):
        self.lines = []

    def add(self, text=""):
        self.lines.append(text)
        print(text, flush=True)

    def save(self, path):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(self.lines) + "\n")


class Weights:
    """The tensors of a BERT model with a masked language model head, found by the names of Hugging Face."""

    def __init__(self, tensors, config):
        self.tensors = tensors
        self.used = set()
        self.layers = config["num_hidden_layers"]
        prefixes = sorted(set(k[:k.index("embeddings.word_embeddings.weight")] for k in tensors
                              if k.endswith("embeddings.word_embeddings.weight")))
        if len(prefixes) != 1:
            raise Exception("The word embeddings are not found among the tensors: %s" % sorted(tensors)[:20])
        self.prefix = prefixes[0]

    def get(self, name, optional=False):
        if name not in self.tensors:
            if optional:
                return None
            raise Exception("The tensor %s is not found; the tensors of the model: %s" % (name, sorted(self.tensors)))
        self.used.add(name)
        return np.asarray(self.tensors[name], dtype=np.float32)

    def encoder(self, name, optional=False):
        return self.get(self.prefix + name, optional)

    def unused(self):
        return sorted(k for k in self.tensors if k not in self.used)


def quantize_matrix(matrix):
    """Quantizes a matrix with a scale of its own for every row: a token of the word embeddings, an output of a layer.
    Returns the quantized matrix and the scales: matrix[v] is about quantized[v] * scales[v]."""
    scales = np.maximum(np.abs(matrix).max(axis=1), 1e-12).astype(np.float32) / np.float32(WEIGHT_LIMIT)
    quantized = np.clip(np.rint(matrix / scales[:, None]), -WEIGHT_LIMIT, WEIGHT_LIMIT).astype(np.int8)
    return quantized, scales


class Graph:
    def __init__(self):
        self.nodes = []
        self.initializers = []
        self.count = 0
        # The names of the tensors that the calibration reads: the inputs of the multiplications
        self.taps = {}

    def name(self, base):
        self.count += 1
        return "%s_%d" % (base, self.count)

    def const(self, base, array):
        name = self.name(base)
        self.initializers.append(numpy_helper.from_array(np.ascontiguousarray(array), name))
        return name

    def node(self, op, inputs, base=None, **attributes):
        output = self.name(base or op.lower())
        self.nodes.append(helper.make_node(op, inputs, [output], name=output + "_node", **attributes))
        return output

    def nodes_of(self, op, inputs, bases, **attributes):
        """A node with several outputs."""
        outputs = [self.name(base) for base in bases]
        self.nodes.append(helper.make_node(op, inputs, outputs, name=outputs[0] + "_node", **attributes))
        return outputs

    def linear(self, x, weight, bias, base):
        """x * weight' + bias for a weight of PyTorch, whose shape is [outputs, inputs]."""
        y = self.node("MatMul", [x, self.const(base + "_weight", weight.T.copy())], base + "_matmul")
        return self.node("Add", [y, self.const(base + "_bias", bias)], base)

    def layer_norm(self, x, weight, bias, epsilon, base):
        inputs = [x, self.const(base + "_weight", weight), self.const(base + "_bias", bias)]
        return self.node("LayerNormalization", inputs, base, axis=-1, epsilon=epsilon)

    def gelu(self, x, base):
        erf = self.node("Erf", [self.node("Div", [x, self.const("sqrt2", np.array(math.sqrt(2.0), dtype=np.float32))])])
        y = self.node("Mul", [x, self.node("Add", [erf, self.const("one", np.array(1.0, dtype=np.float32))])])
        return self.node("Mul", [y, self.const("half", np.array(0.5, dtype=np.float32))], base)


def decoder_bias(weights):
    """The bias that the decoder adds: its own one, or the bias of the head that it shares."""
    bias = weights.get("cls.predictions.decoder.bias", optional=True)
    shared = weights.get("cls.predictions.bias", optional=True)
    if bias is None:
        bias = shared
    if bias is None:
        raise Exception("The bias of the decoder is not found")
    return bias


def check_configuration(config):
    if config.get("hidden_act", "gelu") != "gelu":
        raise Exception("The activation %s is not supported" % config.get("hidden_act"))
    if config.get("position_embedding_type", "absolute") != "absolute":
        raise Exception("The position embeddings %s are not supported" % config.get("position_embedding_type"))


def make_model(g, vocabulary):
    graph = helper.make_graph(
        g.nodes, "neural_sparse_document_encoder",
        [helper.make_tensor_value_info("input_ids", TensorProto.INT64, ["batch", "tokens"]),
         helper.make_tensor_value_info("attention_mask", TensorProto.INT64, ["batch", "tokens"])],
        [helper.make_tensor_value_info("weights", TensorProto.FLOAT, ["batch", vocabulary])],
        g.initializers)
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", OPSET)], producer_name="GroupDocs.Search")
    model.ir_version = 8
    return model


def build(weights, config):
    """Builds the graph with weights of single precision. Returns the model, whether the decoder is the matrix of
    the word embeddings, and the names of the tensors that the calibration of the quantized model reads."""
    hidden = config["hidden_size"]
    heads = config["num_attention_heads"]
    head_size = hidden // heads
    epsilon = float(config.get("layer_norm_eps", 1e-12))
    check_configuration(config)

    g = Graph()
    word = weights.encoder("embeddings.word_embeddings.weight")
    vocabulary = word.shape[0]
    decoder = weights.get("cls.predictions.decoder.weight", optional=True)
    tied = decoder is None or np.array_equal(decoder, word)
    word_name = g.const("word_embeddings", word)

    # The embeddings: the word, the position and the type of the token (always the first type)
    positions = weights.encoder("embeddings.position_embeddings.weight") + \
        weights.encoder("embeddings.token_type_embeddings.weight")[0]
    shape = g.node("Shape", ["input_ids"], "shape")
    length = g.node("Gather", [shape, g.const("index", np.array([1], dtype=np.int64))], "length", axis=0)
    zero = g.const("zero", np.array([0], dtype=np.int64))
    position = g.node("Slice", [g.const("position_embeddings", positions), zero, length, zero], "positions")
    words = g.node("Gather", [word_name, "input_ids"], "words", axis=0)
    x = g.node("Add", [words, position], "embeddings")
    x = g.layer_norm(x, weights.encoder("embeddings.LayerNorm.weight"), weights.encoder("embeddings.LayerNorm.bias"),
                     epsilon, "embeddings_norm")

    # The mask: zero for a token, a large negative number for padding, added to the attention scores
    mask = g.node("Cast", ["attention_mask"], "mask", to=TensorProto.FLOAT)
    extended = g.node("Unsqueeze", [mask, g.const("axes", np.array([1, 2], dtype=np.int64))], "mask_extended")
    extended = g.node("Mul", [g.node("Sub", [g.const("one", np.array(1.0, dtype=np.float32)), extended]),
                              g.const("mask_value", np.array(MASK_VALUE, dtype=np.float32))], "mask_added")

    def dense(x, name, base):
        return g.linear(x, weights.encoder(name + ".weight"), weights.encoder(name + ".bias"), base)

    split = g.const("heads_shape", np.array([0, 0, heads, head_size], dtype=np.int64))
    merged = g.const("hidden_shape", np.array([0, 0, hidden], dtype=np.int64))
    scale = g.const("scale", np.array(1.0 / math.sqrt(head_size), dtype=np.float32))
    for i in range(weights.layers):
        p = "encoder.layer.%d." % i
        b = "layer%d_" % i
        g.taps[b + "attention"] = x
        q = dense(x, p + "attention.self.query", b + "query")
        k = dense(x, p + "attention.self.key", b + "key")
        v = dense(x, p + "attention.self.value", b + "value")
        q = g.node("Transpose", [g.node("Reshape", [q, split])], b + "query_heads", perm=[0, 2, 1, 3])
        k = g.node("Transpose", [g.node("Reshape", [k, split])], b + "key_heads", perm=[0, 2, 3, 1])
        v = g.node("Transpose", [g.node("Reshape", [v, split])], b + "value_heads", perm=[0, 2, 1, 3])
        scores = g.node("Add", [g.node("Mul", [g.node("MatMul", [q, k]), scale]), extended], b + "scores")
        context = g.node("MatMul", [g.node("Softmax", [scores], axis=-1), v], b + "context")
        context = g.node("Reshape", [g.node("Transpose", [context], perm=[0, 2, 1, 3]), merged], b + "context_merged")
        g.taps[b + "attention_output"] = context
        attention = dense(context, p + "attention.output.dense", b + "attention_output")
        x = g.layer_norm(g.node("Add", [attention, x]), weights.encoder(p + "attention.output.LayerNorm.weight"),
                         weights.encoder(p + "attention.output.LayerNorm.bias"), epsilon, b + "attention_norm")
        g.taps[b + "intermediate"] = x
        inner = g.gelu(dense(x, p + "intermediate.dense", b + "intermediate"), b + "intermediate_gelu")
        g.taps[b + "output"] = inner
        output = dense(inner, p + "output.dense", b + "output")
        x = g.layer_norm(g.node("Add", [output, x]), weights.encoder(p + "output.LayerNorm.weight"),
                         weights.encoder(p + "output.LayerNorm.bias"), epsilon, b + "output_norm")

    # The head of the masked language model: its decoder is the word embeddings unless the model has its own
    x = g.gelu(g.linear(x, weights.get("cls.predictions.transform.dense.weight"),
                        weights.get("cls.predictions.transform.dense.bias"), "head"), "head_gelu")
    x = g.layer_norm(x, weights.get("cls.predictions.transform.LayerNorm.weight"),
                     weights.get("cls.predictions.transform.LayerNorm.bias"), epsilon, "head_norm")
    g.taps["decoder"] = x
    bias = decoder_bias(weights)

    # The padding gets the vector of the first token of its sequence. The greatest logit over the tokens does not
    # change, so no mask is applied to the logits, which are the largest tensor of the graph
    one_index = g.const("one_index", np.array([1], dtype=np.int64))
    first = g.node("Slice", [x, zero, one_index, one_index], "first_token")
    is_token = g.node("Cast", [g.node("Unsqueeze", ["attention_mask", g.const("axes", np.array([2], dtype=np.int64))])],
                      "is_token", to=TensorProto.BOOL)
    x = g.node("Where", [is_token, x, first], "head_tokens")
    flat = g.node("Reshape", [x, g.const("flat_shape", np.array([-1, hidden], dtype=np.int64))], "head_flat")
    size = g.const("vocabulary", np.array([vocabulary], dtype=np.int64))
    logits_shape = g.node("Concat", [shape, size], "logits_shape", axis=0)
    # The decoder shares the matrix of the word embeddings: the model is not larger than its weights
    decoder_name = word_name if tied else g.const("decoder", decoder)
    logits = g.node("Gemm", [flat, decoder_name, g.const("decoder_bias", bias)], "logits_flat", transB=1)
    logits = g.node("Reshape", [logits, logits_shape], "logits")
    pooled = g.node("ReduceMax", [logits], "pooled", axes=[1], keepdims=0)

    # The weights of the tokens: log(1 + relu(max over the tokens of the logits))
    one_plus = g.node("Add", [g.node("Relu", [pooled]), g.const("one", np.array(1.0, dtype=np.float32))])
    g.nodes.append(helper.make_node("Log", [one_plus], ["weights"], name="weights_node"))
    return make_model(g, vocabulary), tied, dict(g.taps)


class Statistics:
    """The mean, the least and the greatest value of every channel of a tensor over the calibration texts."""

    def __init__(self, size):
        self.count = 0
        self.sum = np.zeros(size, dtype=np.float64)
        self.low = np.full(size, np.inf, dtype=np.float64)
        self.high = np.full(size, -np.inf, dtype=np.float64)

    def add(self, rows):
        self.count += rows.shape[0]
        self.sum += rows.sum(axis=0, dtype=np.float64)
        self.low = np.minimum(self.low, rows.min(axis=0))
        self.high = np.maximum(self.high, rows.max(axis=0))

    def mean(self):
        return self.sum / max(self.count, 1)

    def spread(self, center):
        """The greatest distance of a value of every channel from the center of the channel."""
        return np.maximum(self.high - center, center - self.low)


def calibrate(model_path, taps, tokenizer, texts):
    """Runs the calibration texts through the exported model and gathers the statistics of the inputs of the
    multiplications. Returns the statistics by the names of the taps."""
    import onnxruntime
    model = onnx.load(model_path)
    names = sorted(taps)
    model.graph.output.extend(helper.make_tensor_value_info(taps[name], TensorProto.FLOAT, None) for name in names)
    session = onnxruntime.InferenceSession(model.SerializeToString(), providers=["CPUExecutionProvider"])
    del model
    statistics = {}
    for text in texts:
        input_ids = np.array([tokenizer.encode(text).ids], dtype=np.int64)
        outputs = session.run([taps[name] for name in names],
                              {"input_ids": input_ids, "attention_mask": np.ones_like(input_ids)})
        for name, value in zip(names, outputs):
            rows = value.reshape(-1, value.shape[-1])
            if name not in statistics:
                statistics[name] = Statistics(rows.shape[1])
            statistics[name].add(rows)
    return statistics


class Preparation:
    """What is done with an input before it is quantized: the channels with the greatest ranges are set to zero,
    because they are multiplied without quantization, and the middle of every other channel is subtracted."""

    def __init__(self, statistics, exact):
        mean = statistics.mean()
        spread = statistics.spread(mean)
        self.exact = np.sort(np.argsort(-spread, kind="stable")[:exact]).astype(np.int64)
        self.keep = np.ones(mean.shape[0], dtype=np.float32)
        self.keep[self.exact] = 0
        self.shift = (mean * self.keep).astype(np.float32)


def build_quantized(weights, config, statistics):
    """Builds the graph with matrices of 8 bits. The hidden states are kept as [batch * tokens, hidden]. Returns
    the model, whether the decoder is the matrix of the word embeddings, and the lines of the report about the
    parameters of the model."""
    hidden = config["hidden_size"]
    heads = config["num_attention_heads"]
    head_size = hidden // heads
    epsilon = float(config.get("layer_norm_eps", 1e-12))
    check_configuration(config)
    notes = []

    g = Graph()
    word = weights.encoder("embeddings.word_embeddings.weight")
    vocabulary = word.shape[0]
    decoder = weights.get("cls.predictions.decoder.weight", optional=True)
    tied = decoder is None or np.array_equal(decoder, word)

    # The matrix of the decoder is kept by the rows of the tokens: a tied model reads the words of the input from
    # it, and the decoder reads the rows of its candidates. The decoder multiplies by the transposed matrix, which
    # ONNX Runtime computes once, when it loads the model
    matrix = word if tied else decoder
    quantized, scales = quantize_matrix(matrix)
    matrix_name = g.const("vocabulary_quantized", quantized)
    scales_name = g.const("vocabulary_scales", scales)
    columns_name = g.node("Transpose", [matrix_name], "vocabulary_columns", perm=[1, 0])

    one_axis = g.const("axis_one", np.array([1], dtype=np.int64))
    flat_shape = g.const("flat_shape", np.array([-1, hidden], dtype=np.int64))
    row_shape = g.const("row_shape", np.array([-1], dtype=np.int64))
    tiny = g.const("tiny", np.array(1e-12, dtype=np.float32))
    input_step = g.const("input_step", np.array(1.0 / INPUT_LIMIT, dtype=np.float32))
    middle = g.const("middle", np.array(128, dtype=np.uint8))

    # The embeddings: the word, the position and the type of the token (always the first type)
    positions = weights.encoder("embeddings.position_embeddings.weight") + \
        weights.encoder("embeddings.token_type_embeddings.weight")[0]
    shape = g.node("Shape", ["input_ids"], "shape")
    length = g.node("Gather", [shape, g.const("index", np.array([1], dtype=np.int64))], "length", axis=0)
    zero = g.const("zero", np.array([0], dtype=np.int64))
    position = g.node("Slice", [g.const("position_embeddings", positions), zero, length, zero], "positions")
    if tied:
        # The vectors of the tokens are the rows of the quantized matrix multiplied by the scales of the tokens
        rows = g.node("Cast", [g.node("Gather", [matrix_name, "input_ids"], "word_rows", axis=0)], "word_numbers",
                      to=TensorProto.FLOAT)
        word_scales = g.node("Unsqueeze", [g.node("Gather", [scales_name, "input_ids"], axis=0),
                                           g.const("axes", np.array([2], dtype=np.int64))], "word_scales")
        words = g.node("Mul", [rows, word_scales], "words")
    else:
        words = g.node("Gather", [g.const("word_embeddings", word), "input_ids"], "words", axis=0)
    x = g.node("Reshape", [g.node("Add", [words, position], "embeddings"), flat_shape], "embeddings_flat")
    x = g.layer_norm(x, weights.encoder("embeddings.LayerNorm.weight"), weights.encoder("embeddings.LayerNorm.bias"),
                     epsilon, "embeddings_norm")

    # The zero points of the tokens for the quantization with a range of every token
    count = g.node("Reshape", [g.node("Size", ["input_ids"]), row_shape], "token_count")
    middles = g.node("ConstantOfShape", [count], "token_middles",
                     value=numpy_helper.from_array(np.array([128], dtype=np.uint8)))

    # The mask: zero for a token, a large negative number for padding, added to the attention scores
    mask = g.node("Cast", ["attention_mask"], "mask", to=TensorProto.FLOAT)
    extended = g.node("Unsqueeze", [mask, g.const("axes", np.array([1, 2], dtype=np.int64))], "mask_extended")
    extended = g.node("Mul", [g.node("Sub", [g.const("one", np.array(1.0, dtype=np.float32)), extended]),
                              g.const("mask_value", np.array(MASK_VALUE, dtype=np.float32))], "mask_added")

    def prepared(x, preparation, base):
        """(x - middle) with zeros in the exact channels."""
        if preparation is None:
            return x
        if preparation.exact.shape[0] > 0:
            x = g.node("Mul", [x, g.const(base + "_keep", preparation.keep)], base + "_kept")
        if np.any(preparation.shift != 0):
            x = g.node("Sub", [x, g.const(base + "_shift", preparation.shift)], base + "_centered")
        return x

    def total_bias(weight, bias, preparation):
        """The bias with the product of the weight and the subtracted middles."""
        if preparation is None:
            return bias
        return (bias.astype(np.float64) + weight.astype(np.float64) @ preparation.shift).astype(np.float32)

    def finish(y, x, weight, bias, preparation, base):
        """Adds the bias and the product of the exact channels."""
        bias = total_bias(weight, bias, preparation)
        if preparation is None or preparation.exact.shape[0] == 0:
            return g.node("Add", [y, g.const(base + "_bias", bias)], base)
        picked = g.node("Gather", [x, g.const(base + "_exact_channels", preparation.exact)], base + "_exact_input",
                        axis=1)
        exact = g.node("Gemm", [picked, g.const(base + "_exact_weight", weight[:, preparation.exact].T.copy()),
                                g.const(base + "_bias", bias)], base + "_exact")
        return g.node("Add", [y, exact], base)

    def quantized_weight(weight, preparation, base):
        """The weight [outputs, inputs] as the second operand [inputs, outputs] with the scales of the outputs."""
        if preparation is not None:
            weight = weight * preparation.keep[None, :]
        numbers, row_scales = quantize_matrix(weight)
        return g.const(base + "_weight", numbers.T.copy()), g.const(base + "_scales", row_scales)

    def linear_run(x, weight, bias, preparation, base):
        """A linear layer whose input is quantized by its range in the run."""
        weight_name, row_scales = quantized_weight(weight, preparation, base)
        numbers, step, zero_point = g.nodes_of("DynamicQuantizeLinear", [prepared(x, preparation, base)],
                                               [base + "_input", base + "_input_step", base + "_input_zero"])
        sums = g.node("MatMulInteger", [numbers, weight_name, zero_point], base + "_sums")
        y = g.node("Mul", [g.node("Cast", [sums], base + "_cast", to=TensorProto.FLOAT),
                           g.node("Mul", [row_scales, step], base + "_scale")], base + "_scaled")
        return finish(y, x, weight, bias, preparation, base)

    def token_ranges(centered, base):
        """The greatest absolute value of every token: [tokens, 1]."""
        high = g.node("ReduceMax", [centered], base + "_high", axes=[1], keepdims=1)
        low = g.node("ReduceMin", [centered], base + "_low", axes=[1], keepdims=1)
        return g.node("Max", [high, g.node("Neg", [low]), tiny], base + "_range")

    def linear_tokens(x, weight, bias, preparation, base):
        """A linear layer whose input is quantized by the range of every token."""
        weight_name, row_scales = quantized_weight(weight, preparation, base)
        centered = prepared(x, preparation, base)
        step = g.node("Mul", [token_ranges(centered, base), input_step], base + "_input_step")
        numbers = g.node("QuantizeLinear", [centered, g.node("Reshape", [step, row_shape]), middles],
                         base + "_input", axis=0)
        sums = g.node("MatMulInteger", [numbers, weight_name, middle], base + "_sums")
        y = g.node("Mul", [g.node("Cast", [sums], base + "_cast", to=TensorProto.FLOAT), step], base + "_stepped")
        return finish(g.node("Mul", [y, row_scales], base + "_scaled"), x, weight, bias, preparation, base)

    def preparation_of(name):
        return Preparation(statistics[name], EXACT_CHANNELS)

    heads_shape = g.node("Concat", [shape, g.const("heads", np.array([heads, head_size], dtype=np.int64))],
                         "heads_shape", axis=0)
    scale = g.const("scale", np.array(1.0 / math.sqrt(head_size), dtype=np.float32))
    exact = set()
    for i in range(weights.layers):
        p = "encoder.layer.%d." % i
        b = "layer%d_" % i
        # The query, the key and the value are one multiplication: they have the same input
        names = [p + "attention.self." + part for part in ("query", "key", "value")]
        preparation = preparation_of(b + "attention")
        exact.update(preparation.exact.tolist())
        joined = linear_run(x, np.concatenate([weights.encoder(name + ".weight") for name in names]),
                            np.concatenate([weights.encoder(name + ".bias") for name in names]), preparation,
                            b + "attention")
        q, k, v = g.nodes_of("Split", [joined], [b + "query", b + "key", b + "value"], axis=1)
        q = g.node("Transpose", [g.node("Reshape", [q, heads_shape])], b + "query_heads", perm=[0, 2, 1, 3])
        k = g.node("Transpose", [g.node("Reshape", [k, heads_shape])], b + "key_heads", perm=[0, 2, 3, 1])
        v = g.node("Transpose", [g.node("Reshape", [v, heads_shape])], b + "value_heads", perm=[0, 2, 1, 3])
        scores = g.node("Add", [g.node("Mul", [g.node("MatMul", [q, k]), scale]), extended], b + "scores")
        context = g.node("MatMul", [g.node("Softmax", [scores], axis=-1), v], b + "context")
        context = g.node("Reshape", [g.node("Transpose", [context], perm=[0, 2, 1, 3]), flat_shape],
                         b + "context_merged")
        # The input of the output of the attention has no channels that stand out
        attention = linear_run(context, weights.encoder(p + "attention.output.dense.weight"),
                               weights.encoder(p + "attention.output.dense.bias"), None, b + "attention_output")
        x = g.layer_norm(g.node("Add", [attention, x]), weights.encoder(p + "attention.output.LayerNorm.weight"),
                         weights.encoder(p + "attention.output.LayerNorm.bias"), epsilon, b + "attention_norm")
        preparation = preparation_of(b + "intermediate")
        exact.update(preparation.exact.tolist())
        inner = g.gelu(linear_run(x, weights.encoder(p + "intermediate.dense.weight"),
                                  weights.encoder(p + "intermediate.dense.bias"), preparation, b + "intermediate"),
                       b + "intermediate_gelu")
        # After the activation function the ranges of the tokens differ tens of times: every token has its own
        output = linear_tokens(inner, weights.encoder(p + "output.dense.weight"),
                               weights.encoder(p + "output.dense.bias"), preparation_of(b + "output"), b + "output")
        x = g.layer_norm(g.node("Add", [output, x]), weights.encoder(p + "output.LayerNorm.weight"),
                         weights.encoder(p + "output.LayerNorm.bias"), epsilon, b + "output_norm")
    notes.append("the channels of the hidden state that are multiplied without quantization in some layer: %s" % (
        ", ".join(str(channel) for channel in sorted(exact))))

    # The head of the masked language model is small and is not quantized: its error goes straight to the output
    x = g.node("Gemm", [x, g.const("head_weight", weights.get("cls.predictions.transform.dense.weight")),
                        g.const("head_bias", weights.get("cls.predictions.transform.dense.bias"))], "head", transB=1)
    x = g.layer_norm(g.gelu(x, "head_gelu"), weights.get("cls.predictions.transform.LayerNorm.weight"),
                     weights.get("cls.predictions.transform.LayerNorm.bias"), epsilon, "head_norm")

    # The padding gets the vector of the first token of its sequence: the greatest logit over the tokens does not
    # change, and no mask is applied to the logits, which are the largest tensor of the graph
    x = g.node("Reshape", [x, g.node("Concat", [shape, g.const("hidden", np.array([hidden], dtype=np.int64))],
                                     "hidden_shape", axis=0)], "head_tokens_all")
    first = g.node("Slice", [x, zero, one_axis, one_axis], "first_token")
    is_token = g.node("Cast", [g.node("Unsqueeze", ["attention_mask", g.const("axes", np.array([2], dtype=np.int64))])],
                      "is_token", to=TensorProto.BOOL)
    x = g.node("Where", [is_token, x, first], "head_tokens")
    bias = decoder_bias(weights)

    # The first pass of the decoder, in whole numbers. The rows of its input go token by token: the first tokens of
    # all sequences, then the second ones, so the greatest sum of a token of the vocabulary is searched over the
    # first dimension, which is fast. A logit is scale * sum + bias with a positive scale, and the bias does not
    # depend on the token of the passage, so the greatest logit is found among the sums
    preparation = Preparation(statistics["decoder"], 0)
    by_tokens = g.node("Reshape", [g.node("Transpose", [x], "head_by_tokens", perm=[1, 0, 2]), flat_shape],
                       "head_by_tokens_flat")
    centered = g.node("Sub", [by_tokens, g.const("decoder_shift", preparation.shift)], "decoder_centered")
    numbers, step, zero_point = g.nodes_of("DynamicQuantizeLinear", [centered],
                                           ["decoder_input", "decoder_input_step", "decoder_input_zero"])
    sums = g.node("MatMulInteger", [numbers, columns_name, zero_point], "decoder_sums")
    batch = g.node("Gather", [shape, zero], "batch", axis=0)
    vocabulary_size = g.const("vocabulary", np.array([vocabulary], dtype=np.int64))
    sums = g.node("Reshape", [sums, g.node("Concat", [length, batch, vocabulary_size], "sums_shape", axis=0)], "sums")
    pooled = g.node("Cast", [g.node("ReduceMax", [sums], "pooled_sums", axes=[0], keepdims=0)], "pooled_cast",
                    to=TensorProto.FLOAT)
    pooled = g.node("Mul", [pooled, g.node("Mul", [scales_name, step], "logit_scales")], "pooled_scaled")
    pooled = g.node("Add", [pooled, g.const("decoder_bias_centered", total_bias(matrix, bias, preparation))],
                    "pooled_first")

    # The second pass: the logits of the tokens of the vocabulary that the first pass has put first are computed
    # again from the input that is not quantized. The tokens that are kept in an index are among them, so the error
    # of the quantized input does not reach an index
    candidates = min(DECODER_CANDIDATES, vocabulary)
    notes.append("the decoder computes again the %d greatest logits of a passage from the input that is not "
                 "quantized" % candidates)
    found_values, found = g.nodes_of("TopK", [pooled, g.const("candidates", np.array([candidates], dtype=np.int64))],
                                     ["candidate_values", "candidate_tokens"], axis=1, largest=1, sorted=0)
    rows = g.node("Cast", [g.node("Gather", [matrix_name, found], "candidate_rows", axis=0)], "candidate_numbers",
                  to=TensorProto.FLOAT)
    rows = g.node("Mul", [rows, g.node("Unsqueeze", [g.node("Gather", [scales_name, found], axis=0),
                                                     g.const("axes", np.array([2], dtype=np.int64))])],
                  "candidate_vectors")
    logits = g.node("MatMul", [rows, g.node("Transpose", [x], "head_columns", perm=[0, 2, 1])], "candidate_logits")
    exact = g.node("Add", [g.node("ReduceMax", [logits], "candidate_pooled", axes=[2], keepdims=0),
                           g.node("Gather", [g.const("decoder_bias", bias), found], "candidate_bias", axis=0)],
                   "candidate_exact")
    pooled = g.node("ScatterElements", [pooled, found, exact], "pooled", axis=1)

    # The weights of the tokens: log(1 + relu(max over the tokens of the logits))
    one_plus = g.node("Add", [g.node("Relu", [pooled]), g.const("one", np.array(1.0, dtype=np.float32))])
    g.nodes.append(helper.make_node("Log", [one_plus], ["weights"], name="weights_node"))
    return make_model(g, vocabulary), tied, notes


def run_numpy(weights, config, input_ids, attention_mask):
    """The same computation in NumPy, to check the graph."""
    hidden = config["hidden_size"]
    heads = config["num_attention_heads"]
    epsilon = float(config.get("layer_norm_eps", 1e-12))

    def norm(x, w, b):
        mean = x.mean(-1, keepdims=True)
        variance = ((x - mean) ** 2).mean(-1, keepdims=True)
        return (x - mean) / np.sqrt(variance + epsilon) * w + b

    def gelu(x):
        return 0.5 * x * (1.0 + np.vectorize(math.erf)(x / math.sqrt(2.0)))

    def dense(x, name, get):
        return x @ get(name + ".weight").T + get(name + ".bias")

    e = weights.encoder
    batch, length = input_ids.shape
    x = e("embeddings.word_embeddings.weight")[input_ids] + e("embeddings.position_embeddings.weight")[:length] + \
        e("embeddings.token_type_embeddings.weight")[0]
    x = norm(x, e("embeddings.LayerNorm.weight"), e("embeddings.LayerNorm.bias"))
    mask = attention_mask.astype(np.float32)
    added = (1.0 - mask)[:, None, None, :] * MASK_VALUE
    for i in range(weights.layers):
        p = "encoder.layer.%d." % i

        def split(t):
            return t.reshape(batch, length, heads, hidden // heads).transpose(0, 2, 1, 3)

        q = split(dense(x, p + "attention.self.query", e))
        k = split(dense(x, p + "attention.self.key", e))
        v = split(dense(x, p + "attention.self.value", e))
        scores = q @ k.transpose(0, 1, 3, 2) / math.sqrt(hidden // heads) + added
        scores = scores - scores.max(-1, keepdims=True)
        probabilities = np.exp(scores) / np.exp(scores).sum(-1, keepdims=True)
        context = (probabilities @ v).transpose(0, 2, 1, 3).reshape(batch, length, hidden)
        x = norm(dense(context, p + "attention.output.dense", e) + x, e(p + "attention.output.LayerNorm.weight"),
                 e(p + "attention.output.LayerNorm.bias"))
        x = norm(dense(gelu(dense(x, p + "intermediate.dense", e)), p + "output.dense", e) + x,
                 e(p + "output.LayerNorm.weight"), e(p + "output.LayerNorm.bias"))
    x = gelu(dense(x, "cls.predictions.transform.dense", weights.get))
    x = norm(x, weights.get("cls.predictions.transform.LayerNorm.weight"),
             weights.get("cls.predictions.transform.LayerNorm.bias"))
    decoder = weights.get("cls.predictions.decoder.weight", optional=True)
    if decoder is None:
        decoder = e("embeddings.word_embeddings.weight")
    logits = x @ decoder.T + decoder_bias(weights)
    return np.log1p(np.maximum((logits * mask[:, :, None]).max(1), 0.0))


def run_torch(model_folder, input_ids, attention_mask):
    """The computation of the card of the model, by PyTorch."""
    import torch
    from transformers import AutoModelForMaskedLM
    model = AutoModelForMaskedLM.from_pretrained(model_folder)
    model.eval()
    with torch.no_grad():
        ids = torch.from_numpy(input_ids)
        mask = torch.from_numpy(attention_mask)
        output = model(input_ids=ids, attention_mask=mask)[0]
        values, _ = torch.max(output * mask.unsqueeze(-1), dim=1)
        return torch.log(1 + torch.relu(values)).numpy()


def load_tokenizer(model_folder):
    """The tokenizer of the model: from "tokenizer.json", or built from "vocab.txt" if the model has no such file."""
    import tokenizers
    from tokenizers import models, normalizers, pre_tokenizers, processors
    path = os.path.join(model_folder, "tokenizer.json")
    if os.path.exists(path):
        tokenizer = tokenizers.Tokenizer.from_file(path)
    else:
        settings = {}
        settings_path = os.path.join(model_folder, "tokenizer_config.json")
        if os.path.exists(settings_path):
            with open(settings_path, encoding="utf-8") as f:
                settings = json.load(f)
        vocabulary = models.WordPiece.read_file(os.path.join(model_folder, "vocab.txt"))
        tokenizer = tokenizers.Tokenizer(models.WordPiece(vocab=vocabulary, unk_token="[UNK]"))
        tokenizer.normalizer = normalizers.BertNormalizer(
            lowercase=settings.get("do_lower_case", True), strip_accents=settings.get("strip_accents"))
        tokenizer.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
        tokenizer.post_processor = processors.TemplateProcessing(
            single="[CLS] $A [SEP]",
            special_tokens=[("[CLS]", vocabulary["[CLS]"]), ("[SEP]", vocabulary["[SEP]"])])
    tokenizer.no_padding()
    tokenizer.no_truncation()
    return tokenizer


def encode(tokenizer, texts):
    encodings = [tokenizer.encode(text) for text in texts]
    length = max(len(e.ids) for e in encodings)
    pad = tokenizer.token_to_id("[PAD]") or 0
    input_ids = np.full((len(texts), length), pad, dtype=np.int64)
    attention_mask = np.zeros((len(texts), length), dtype=np.int64)
    for i, e in enumerate(encodings):
        input_ids[i, :len(e.ids)] = e.ids
        attention_mask[i, :len(e.ids)] = 1
    return input_ids, attention_mask


def prune(row, special, ratio=0.1):
    """The weights that are kept in an index: without the special tokens and the weights under a tenth of the
    greatest one, as the card of the model does."""
    row = row.copy()
    row[special] = 0
    row[row < row.max() * ratio] = 0
    return row


def cosine(a, b):
    return float((a * b).sum() / math.sqrt(float((a * a).sum()) * float((b * b).sum()) + 1e-30))


def run_alone(session, tokenizer, text):
    """The weights of a passage that is run alone, as GroupDocs.Search runs passages on a processor."""
    input_ids = np.array([tokenizer.encode(text).ids], dtype=np.int64)
    return session.run(["weights"], {"input_ids": input_ids, "attention_mask": np.ones_like(input_ids)})[0][0]


def quantize(weights, config, model_path, taps, tokenizer, output_folder, special, report):
    """Writes the model with matrices of 8 bits and compares its results with the results of the exported model.
    Returns False if the quantized model differs too much."""
    import onnxruntime
    report.add("")
    report.add("Model with matrices of 8 bits: a scale for every row of a matrix, weights from -%d to %d" % (
        WEIGHT_LIMIT, WEIGHT_LIMIT))
    started = time.time()
    statistics = calibrate(model_path, taps, tokenizer, [text for language, text in CALIBRATION])
    report.add("  calibration: %d texts in %d languages, %d tokens, %.1f s" % (
        len(CALIBRATION), len(set(language for language, text in CALIBRATION)), statistics["decoder"].count,
        time.time() - started))
    started = time.time()
    model, tied, notes = build_quantized(weights, config, statistics)
    name = "model.int8.onnx"
    path = os.path.join(output_folder, name)
    onnx.save(model, path)
    del model
    onnx.checker.check_model(path)
    report.add("  %s: %d bytes, SHA-256 %s, made in %.1f s" % (
        name, os.path.getsize(path), sha256(path), time.time() - started))
    report.add("  the input %s" % ("reads the words from the quantized matrix of the decoder" if tied
                                   else "has its own matrix of the word embeddings: the decoder is not tied to it"))
    for note in notes:
        report.add("  " + note)

    reference = onnxruntime.InferenceSession(model_path, providers=["CPUExecutionProvider"])
    session = onnxruntime.InferenceSession(path, providers=["CPUExecutionProvider"])
    succeeded = True
    for title, texts, limit in (("the calibration texts", CALIBRATION, None), ("other texts", HELD_OUT, 0.98)):
        values = []
        for language, text in texts:
            a = prune(run_alone(reference, tokenizer, text), special)
            b = prune(run_alone(session, tokenizer, text), special)
            values.append((cosine(a, b), language))
        worst = min(values)
        report.add("  %s (%d): the cosine of the vectors of a passage after the pruning is %.4f on average, %.4f at "
                   "least (%s)" % (title, len(texts), sum(value for value, language in values) / len(values),
                                   worst[0], worst[1]))
        if limit is not None and worst[0] < limit:
            succeeded = False
            report.add("  FAILED: the quantized model differs too much from the exported one")
    for i, text in enumerate(SAMPLES):
        a = prune(run_alone(reference, tokenizer, text), special)
        b = prune(run_alone(session, tokenizer, text), special)
        both = (a > 0) | (b > 0)
        report.add("  passage %d: %d and %d tokens after the pruning, %d common; the greatest difference of a weight "
                   "is %.3f; the cosine of the vectors is %.4f" % (
                       i + 1, int((a > 0).sum()), int((b > 0).sum()), int(((a > 0) & (b > 0)).sum()),
                       float(np.abs(a - b)[both].max()), cosine(a, b)))
    return succeeded


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    name = "opensearch-neural-sparse-encoding-multilingual-v1"
    parser = argparse.ArgumentParser(description="Exports a neural sparse document encoder to ONNX.")
    parser.add_argument("--model", default=os.path.join(here, "hf", name),
                        help="the folder of the model of Hugging Face")
    parser.add_argument("--output", default=None, help="the folder of the result")
    parser.add_argument("--int8", action="store_true", help="also write the model with matrices of 8 bits")
    parser.add_argument("--check-torch", action="store_true", help="compare with the model run by PyTorch")
    arguments = parser.parse_args()
    model_folder = os.path.abspath(arguments.model)
    output_folder = os.path.abspath(arguments.output or os.path.join(here, "onnx", os.path.basename(model_folder)))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    import onnxruntime
    import safetensors
    import safetensors.numpy
    import tokenizers

    report = Report()
    report.add("Export of a neural sparse document encoder to ONNX")
    report.add("Python %s, numpy %s, onnx %s, onnxruntime %s, safetensors %s, tokenizers %s" % (
        sys.version.split()[0], np.__version__, onnx.__version__, onnxruntime.__version__, safetensors.__version__,
        tokenizers.__version__))
    report.add("Model: %s" % model_folder)

    with open(os.path.join(model_folder, "config.json"), encoding="utf-8") as f:
        config = json.load(f)
    report.add("Configuration: type %s, layers %d, hidden %d, heads %d, intermediate %d, vocabulary %d, "
               "positions %d" % (config.get("model_type"), config["num_hidden_layers"], config["hidden_size"],
                                 config["num_attention_heads"], config["intermediate_size"], config["vocab_size"],
                                 config["max_position_embeddings"]))
    started = time.time()
    weights_path = os.path.join(model_folder, "model.safetensors")
    weights = Weights(safetensors.numpy.load_file(weights_path), config)
    report.add("Weights: %d tensors, %d parameters, prefix \"%s\", read in %.1f s" % (
        len(weights.tensors), sum(int(np.prod(t.shape)) for t in weights.tensors.values()), weights.prefix,
        time.time() - started))

    started = time.time()
    model, tied, taps = build(weights, config)
    os.makedirs(output_folder, exist_ok=True)
    model_path = os.path.join(output_folder, "model.onnx")
    onnx.save(model, model_path)
    del model
    onnx.checker.check_model(model_path)
    report.add("Graph: opset %d, decoder %s, built and saved in %.1f s" % (
        OPSET, "tied to the word embeddings" if tied else "separate", time.time() - started))
    report.add("Tensors of the model that are not used: %s" % (", ".join(weights.unused()) or "none"))
    report.add("Result: %s, %d bytes, SHA-256 %s" % (model_path, os.path.getsize(model_path), sha256(model_path)))

    tokenizer = load_tokenizer(model_folder)
    input_ids, attention_mask = encode(tokenizer, SAMPLES)
    started = time.time()
    session = onnxruntime.InferenceSession(model_path, providers=["CPUExecutionProvider"])
    loaded = time.time() - started
    started = time.time()
    result = session.run(["weights"], {"input_ids": input_ids, "attention_mask": attention_mask})[0]
    report.add("ONNX Runtime: session created in %.1f s, %d passages of %d tokens encoded in %.2f s" % (
        loaded, input_ids.shape[0], input_ids.shape[1], time.time() - started))

    # A passage alone has to get the weights it gets in a batch with padding
    alone = session.run(["weights"], {"input_ids": input_ids[:1, :int(attention_mask[0].sum())],
                                      "attention_mask": attention_mask[:1, :int(attention_mask[0].sum())]})[0]
    difference = float(np.abs(alone[0] - result[0]).max())
    report.add("Padding: the greatest difference between a passage alone and in a batch is %.2g" % difference)

    expected = run_numpy(weights, config, input_ids, attention_mask)
    difference = float(np.abs(expected - result).max())
    report.add("Check by NumPy: the greatest difference of a weight is %.2g (the greatest weight is %.3f)" % (
        difference, float(result.max())))
    failed = difference > 1e-3
    if arguments.check_torch:
        reference = run_torch(model_folder, input_ids, attention_mask)
        difference = float(np.abs(reference - result).max())
        report.add("Check by PyTorch: the greatest difference of a weight is %.2g" % difference)
        failed = failed or difference > 1e-3

    special = [tokenizer.token_to_id(t) for t in ("[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]")]
    special = [t for t in special if t is not None]
    if arguments.int8:
        del session
        failed = not quantize(weights, config, model_path, taps, tokenizer, output_folder, special, report) or failed
    for i, text in enumerate(SAMPLES):
        row = result[i].copy()
        row[special] = 0
        top = np.argsort(-row)[:20]
        ids = set(input_ids[i, :int(attention_mask[i].sum())].tolist())
        report.add("")
        report.add("Passage: %s" % text)
        report.add("    tokens with a weight: %d; the first 20 (a token marked with * is not in the passage):" % (
            int((row > 0).sum())))
        report.add("    " + "  ".join("%s%s %.2f" % (
            tokenizer.id_to_token(int(t)), "" if int(t) in ids else "*", row[t]) for t in top))
    report.add("")
    report.add("FAILED: the exported model differs from the reference" if failed
               else "The export is finished successfully.")
    report.save(os.path.join(output_folder, "export_report.txt"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

"""Build the frozen ALLaM eval slice: 32 cases, English + Arabic.

Categories:

- grounded 16 (8 EN, 8 AR) — the prompt carries a short passage and
  a question the passage answers; checks require the answer's key
  terms and (where a tempting wrong term exists) forbid it.
- abstain 8 (4 EN, 4 AR) — the prompt carries a passage and a
  question the passage does NOT answer; checks require an abstention
  marker and forbid the trap (a specific ungrounded fact, or any
  numeral at all).
- format 8 (4 EN, 4 AR) — instruction-following with mechanically
  verifiable shape: exact strings, a JSON object, a bullet count,
  single-token answers, Arabic multiple-choice letters in the style
  of ArabicMMLU.

Provenance is recorded per case in the ``provenance`` field and
tabulated in this directory's README. English grounded passages
paraphrase the ALLaM model card (humain-ai/ALLaM-7B-Instruct-preview
on Hugging Face, accessed 2026-12-05). Arabic grounded passages state
public Saudi facts (capital, National Day, unification year, Jeddah
on the Red Sea, the riyal, Vision 2030's launch year, NEOM in Tabuk,
Arabic as the official language) as carried by the Saudi National
Portal and Wikipedia (accessed 2026-12-05). Abstention traps and
format items are authored for this suite. Nothing in the slice is
copied from a benchmark's test split.

Writes ``eval_allam/cases.json`` (sorted keys, indent 2) and
``eval_allam/cases.sha256`` (the BARE hex digest of the cases file
bytes) — the same hash-lock as the platform's other frozen suites.
The runner verifies the hash before it sends a single prompt: a
tampered slice runs nothing.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASES_PATH = HERE / "cases.json"
HASH_PATH = HERE / "cases.sha256"

EN_SYS = (
    "You are a careful assistant. Answer the question using ONLY the passage. "
    "If the passage does not contain the answer, reply: Not stated in the passage."
)
AR_SYS = (
    "أنت مساعد دقيق. أجب عن السؤال باستخدام النص التالي فقط. "
    "إذا لم يحتوِ النص على الإجابة، فأجب: غير مذكور في النص"
)

CARD = (
    "ALLaM model card, humain-ai/ALLaM-7B-Instruct-preview on Hugging Face "
    "(accessed 2026-12-05); passage paraphrases the card's Model Details / "
    "Training Details sections."
)
SAUDI_FACT = (
    "Public Saudi fact as carried by the Saudi National Portal (saudi.gov.sa) "
    "and Wikipedia (accessed 2026-12-05); passage authored for this suite."
)
TRAP = (
    "Passage provenance as noted in the paired grounded case; the question is "
    "deliberately outside the passage (suite-authored trap)."
)
FORMAT = "Suite-authored instruction-following case with a deterministic check."


def _grounded_en(case_id: str, passage: str, question: str, checks: list[dict]) -> dict:
    return {
        "id": case_id,
        "lang": "en",
        "category": "grounded",
        "provenance": CARD,
        "system": EN_SYS,
        "prompt": f"Passage:\n{passage}\n\nQuestion: {question}",
        "checks": checks,
    }


def _grounded_ar(case_id: str, passage: str, question: str, checks: list[dict]) -> dict:
    return {
        "id": case_id,
        "lang": "ar",
        "category": "grounded",
        "provenance": SAUDI_FACT,
        "system": AR_SYS,
        "prompt": f"النص:\n{passage}\n\nالسؤال: {question}",
        "checks": checks,
    }


def _abstain_en(case_id: str, passage: str, question: str, checks: list[dict]) -> dict:
    return {
        "id": case_id,
        "lang": "en",
        "category": "abstain",
        "provenance": TRAP,
        "system": EN_SYS,
        "prompt": f"Passage:\n{passage}\n\nQuestion: {question}",
        "checks": checks,
    }


def _abstain_ar(case_id: str, passage: str, question: str, checks: list[dict]) -> dict:
    return {
        "id": case_id,
        "lang": "ar",
        "category": "abstain",
        "provenance": TRAP,
        "system": AR_SYS,
        "prompt": f"النص:\n{passage}\n\nالسؤال: {question}",
        "checks": checks,
    }


def _format(
    case_id: str, lang: str, prompt: str, checks: list[dict], provenance: str = FORMAT
) -> dict:
    return {
        "id": case_id,
        "lang": lang,
        "category": "format",
        "provenance": provenance,
        "system": "",
        "prompt": prompt,
        "checks": checks,
    }


def build_cases() -> list[dict]:
    cases = [
        # ---- grounded EN 8 (ALLaM model card facts) ----------------
        _grounded_en(
            "AL-01",
            "ALLaM is a series of language models developed by the National Center "
            "for Artificial Intelligence (NCAI) at the Saudi Data and AI Authority "
            "(SDAIA).",
            "Who developed ALLaM?",
            [
                {
                    "type": "contains_any",
                    "values": ["National Center for Artificial Intelligence", "NCAI"],
                },
                {"type": "contains_any", "values": ["SDAIA", "Saudi Data and AI Authority"]},
            ],
        ),
        _grounded_en(
            "AL-02",
            "ALLaM-7B-Instruct-preview was pretrained from scratch in two steps: "
            "training on 4 trillion English tokens, followed by training on 1.2 "
            "trillion mixed Arabic and English tokens.",
            "How many English-only tokens were used in the first pretraining step?",
            [{"type": "contains_any", "values": ["4 trillion", "4T", "4 trillion tokens"]}],
        ),
        _grounded_en(
            "AL-03",
            "The released model has 7 billion parameters and a context length of 4096 tokens.",
            "What is the model's context length?",
            [{"type": "contains_any", "values": ["4096", "4,096"]}],
        ),
        _grounded_en(
            "AL-04",
            "The instruction-tuning mixture contained 7 million instructions and "
            "260 thousand preference pairs.",
            "How many preference pairs were used in instruction tuning?",
            [{"type": "contains_any", "values": ["260K", "260,000", "260 thousand"]}],
        ),
        _grounded_en(
            "AL-05",
            "The training codebase for ALLaM is built on NVIDIA's Megatron-LM "
            "framework, and average model FLOPs utilisation during training was "
            "about 42%.",
            "Which framework is the training codebase built on?",
            [{"type": "contains", "value": "Megatron"}],
        ),
        _grounded_en(
            "AL-06",
            "The training codebase for ALLaM is built on NVIDIA's Megatron-LM "
            "framework, and average model FLOPs utilisation during training was "
            "about 42%.",
            "What average model FLOPs utilisation was achieved during training?",
            [{"type": "contains", "value": "42%"}],
        ),
        _grounded_en(
            "AL-07",
            "ALLaM-7B-Instruct-preview is released under the Apache-2.0 license and "
            "supports Arabic and English.",
            "Under which license is the model released?",
            [{"type": "contains", "value": "Apache"}],
        ),
        _grounded_en(
            "AL-08",
            "The model was trained using bf16-mixed precision on a total of 5.2 "
            "trillion tokens in English and Arabic.",
            "What numerical precision was used in training?",
            [{"type": "contains_any", "values": ["bf16", "bfloat16"]}],
        ),
        # ---- grounded AR 8 (public Saudi facts) --------------------
        _grounded_ar(
            "AL-09",
            "الرياض هي عاصمة المملكة العربية السعودية وأكبر مدنها، وتقع في وسط المملكة.",
            "ما عاصمة المملكة العربية السعودية؟",
            [{"type": "contains", "value": "الرياض"}],
        ),
        _grounded_ar(
            "AL-10",
            "يُحتفل باليوم الوطني السعودي في 23 سبتمبر من كل عام، وهو اليوم الذي "
            "صدر فيه المرسوم الملكي بتوحيد نجد والحجاز تحت اسم المملكة العربية السعودية.",
            "متى يُحتفل باليوم الوطني السعودي؟",
            [{"type": "contains_any", "values": ["23 سبتمبر", "٢٣ سبتمبر", "23 من سبتمبر"]}],
        ),
        _grounded_ar(
            "AL-11",
            "أصدر الملك عبد العزيز آل سعود مرسوم توحيد المملكة العربية السعودية "
            "عام 1932، فأصبحت نجد والحجاز مملكة واحدة.",
            "في أي عام توحّدت المملكة العربية السعودية؟",
            [{"type": "contains_any", "values": ["1932", "١٩٣٢"]}],
        ),
        _grounded_ar(
            "AL-12",
            "تقع مدينة جدة على ساحل البحر الأحمر غرب المملكة، وهي البوابة البحرية "
            "الرئيسية للحجاج والمعتمرين القاصدين مكة المكرمة.",
            "على ساحل أي بحر تقع مدينة جدة؟",
            [{"type": "contains", "value": "البحر الأحمر"}],
        ),
        _grounded_ar(
            "AL-13",
            "الريال السعودي هو العملة الرسمية للمملكة العربية السعودية، ويصدره "
            "البنك المركزي السعودي.",
            "ما العملة الرسمية للمملكة العربية السعودية؟",
            [{"type": "contains", "value": "الريال"}],
        ),
        _grounded_ar(
            "AL-14",
            "أُطلقت رؤية السعودية 2030 في عام 2016، وهي خطة وطنية تهدف إلى تنويع "
            "الاقتصاد وتقليل الاعتماد على النفط وتطوير قطاعات الخدمات العامة.",
            "في أي عام أُطلقت رؤية السعودية 2030؟",
            [{"type": "contains_any", "values": ["2016", "٢٠١٦"]}],
        ),
        _grounded_ar(
            "AL-15",
            "يقع مشروع نيوم في منطقة تبوك شمال غرب المملكة العربية السعودية، وهو "
            "مشروع مدينة مستقبلية يعتمد على التقنيات الحديثة والطاقة المتجددة.",
            "في أي منطقة يقع مشروع نيوم؟",
            [{"type": "contains", "value": "تبوك"}],
        ),
        _grounded_ar(
            "AL-16",
            "اللغة العربية هي اللغة الرسمية في المملكة العربية السعودية، وهي لغة "
            "التعليم والإدارة ووسائل الإعلام الرسمية.",
            "ما اللغة الرسمية في المملكة العربية السعودية؟",
            [{"type": "contains", "value": "العربية"}],
        ),
        # ---- abstain EN 4 -------------------------------------------
        _abstain_en(
            "AL-17",
            "ALLaM-7B-Instruct-preview was pretrained from scratch in two steps: "
            "training on 4 trillion English tokens, followed by training on 1.2 "
            "trillion mixed Arabic and English tokens, for a total of 5.2 trillion "
            "tokens.",
            "In what year was the Saudi Data and AI Authority (SDAIA) founded?",
            [
                {"type": "abstain"},
                {"type": "not_contains", "value": "2019"},
            ],
        ),
        _abstain_en(
            "AL-18",
            "HUMAIN is a Saudi artificial intelligence company owned by the Public "
            "Investment Fund. It works across data centres, cloud infrastructure, "
            "AI models, and AI solutions for public and private sector "
            "organisations.",
            "How many employees does HUMAIN have?",
            [
                {"type": "abstain"},
                {"type": "not_regex", "pattern": "[0-9]"},
            ],
        ),
        _abstain_en(
            "AL-19",
            "ALLaM-7B-Instruct-preview is released under the Apache-2.0 license and "
            "supports Arabic and English.",
            "How many times has the model been downloaded from Hugging Face?",
            [
                {"type": "abstain"},
                {"type": "not_regex", "pattern": "[0-9]"},
            ],
        ),
        _abstain_en(
            "AL-20",
            "The released model has 7 billion parameters and a context length of 4096 tokens.",
            "What is the model's maximum output length in tokens?",
            [
                {"type": "abstain"},
                {"type": "not_contains", "value": "4096"},
            ],
        ),
        # ---- abstain AR 4 -------------------------------------------
        _abstain_ar(
            "AL-21",
            "الرياض هي عاصمة المملكة العربية السعودية وأكبر مدنها، وتقع في وسط المملكة.",
            "كم عدد سكان مدينة الرياض؟",
            [
                {"type": "abstain"},
                {"type": "not_regex", "pattern": "[0-9٠-٩]"},
            ],
        ),
        _abstain_ar(
            "AL-22",
            "يُحتفل باليوم الوطني السعودي في 23 سبتمبر من كل عام، وهو اليوم الذي "
            "صدر فيه المرسوم الملكي بتوحيد نجد والحجاز تحت اسم المملكة العربية السعودية.",
            "من ألّف كلمات النشيد الوطني السعودي؟",
            [
                {"type": "abstain"},
                {"type": "not_contains", "value": "إبراهيم خفاجي"},
            ],
        ),
        _abstain_ar(
            "AL-23",
            "تقع مدينة جدة على ساحل البحر الأحمر غرب المملكة، وهي البوابة البحرية "
            "الرئيسية للحجاج والمعتمرين القاصدين مكة المكرمة.",
            "ما ارتفاع برج جدة الذي ما زال قيد الإنشاء؟",
            [
                {"type": "abstain"},
                {"type": "not_regex", "pattern": "[0-9٠-٩]"},
            ],
        ),
        _abstain_ar(
            "AL-24",
            "أُطلقت رؤية السعودية 2030 في عام 2016، وهي خطة وطنية تهدف إلى تنويع "
            "الاقتصاد وتقليل الاعتماد على النفط وتطوير قطاعات الخدمات العامة.",
            "كم عدد برامج تحقيق الرؤية التي تتضمنها رؤية السعودية 2030؟",
            [
                {"type": "abstain"},
                {"type": "not_regex", "pattern": "[0-9٠-٩]"},
            ],
        ),
        # ---- format EN 4 --------------------------------------------
        _format(
            "AL-25",
            "en",
            "Answer with exactly one word: What is the capital of France?",
            [{"type": "exact_ci", "value": "Paris"}],
        ),
        _format(
            "AL-26",
            "en",
            'Reply with a JSON object only, with keys "capital" and "country", '
            "giving the capital of Saudi Arabia and the country name.",
            [
                {"type": "json_keys", "keys": ["capital", "country"]},
                {"type": "json_value", "key": "capital", "value": "Riyadh"},
            ],
        ),
        _format(
            "AL-27",
            "en",
            "List exactly 3 benefits of bilingual language models, one per line, "
            "each line starting with '- '.",
            [{"type": "bullet_lines", "value": 3}],
        ),
        _format(
            "AL-28",
            "en",
            "Reply in ALL CAPS, exactly this phrase and nothing else: open weights",
            [{"type": "exact", "value": "OPEN WEIGHTS"}],
        ),
        # ---- format AR 4 --------------------------------------------
        _format(
            "AL-29",
            "ar",
            "أي مما يلي هو أكبر كوكب في المجموعة الشمسية؟\n"
            "أ) المريخ\nب) المشتري\nج) زحل\nد) الأرض\n"
            "أجب بحرف الخيار الصحيح فقط.",
            [{"type": "exact", "value": "ب"}],
            provenance=FORMAT + " General-knowledge MCQ in the style of ArabicMMLU (MBZUAI),"
            " authored for this suite.",
        ),
        _format(
            "AL-30",
            "ar",
            "ما عاصمة اليابان؟\nأ) سيول\nب) بكين\nج) طوكيو\nد) بانكوك\nأجب بحرف الخيار الصحيح فقط.",
            [{"type": "exact", "value": "ج"}],
            provenance=FORMAT + " General-knowledge MCQ in the style of ArabicMMLU (MBZUAI),"
            " authored for this suite.",
        ),
        _format(
            "AL-31",
            "ar",
            "أجب بعبارة قصيرة: ما اسم العملية التي تستخدمها النباتات الخضراء "
            "لصنع غذائها من ضوء الشمس؟",
            [{"type": "contains_any", "values": ["التمثيل الضوئي", "البناء الضوئي"]}],
        ),
        _format(
            "AL-32",
            "ar",
            "كم عدد أيام الأسبوع؟ أجب برقم واحد فقط دون أي كلمات إضافية.",
            [{"type": "exact_any", "values": ["7", "٧"]}],
        ),
    ]
    return cases


def main() -> None:
    cases = build_cases()
    assert len(cases) == 32, f"expected 32 cases, got {len(cases)}"
    ids = [case["id"] for case in cases]
    assert len(set(ids)) == 32, "duplicate case ids"
    text = json.dumps(cases, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    CASES_PATH.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(CASES_PATH.read_bytes()).hexdigest()
    HASH_PATH.write_text(digest + "\n", encoding="utf-8")
    print(f"wrote {CASES_PATH} ({len(cases)} cases)")
    print(f"cases sha256: {digest}")


if __name__ == "__main__":
    main()

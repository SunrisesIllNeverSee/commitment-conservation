"""Summarization and translation without the pipelines that transformers 5 removed.

Same call and return shape as `transformers.pipeline("summarization" | "translation", ...)` in transformers 4:
float32 on the CPU, no truncation, and the model's own task defaults applied under the caller's arguments.

Models load from pinned commits in the safetensors format. Three of them have only an old pickle file on their main
branch, which can run code when loaded and which current torch refuses. Their pinned commits are Hugging Face's own
safetensors conversions, checked tensor by tensor against those files on 2026-12-21.
"""
import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

REVISIONS = {
    "sshleifer/distilbart-cnn-12-6": "e9f0c28b06171c3fc52cd02cc8481cb7350fd32e",
    "Helsinki-NLP/opus-mt-en-de": "0012d6d6ff4b4dd06bee042d3294295f0e587abd",
    "Helsinki-NLP/opus-mt-de-en": "6f6b23ef5ef8a586414ad9d2b7dda64ca5352935",
    "facebook/bart-large-cnn": "37f520fa929c961707657b28798b30c003dd100b",
}
DEFAULT_MODELS = {"summarization": "sshleifer/distilbart-cnn-12-6"}
OUTPUT_KEYS = {"summarization": "summary_text", "translation": "translation_text"}


class Seq2SeqTask:
    def __init__(self, task, model=None):
        name = model or DEFAULT_MODELS[task]
        self.key = OUTPUT_KEYS[task]
        self.tokenizer = AutoTokenizer.from_pretrained(name, revision=REVISIONS[name])
        self.model = AutoModelForSeq2SeqLM.from_pretrained(name, revision=REVISIONS[name], use_safetensors=True).float().to("cpu").eval()
        self.defaults = dict((getattr(self.model.config, "task_specific_params", None) or {}).get(task) or {})
        # The old pipeline put this in front of every input. For distilbart it is one space, and it changes the summary.
        self.prefix = self.defaults.pop("prefix", None) or getattr(self.model.config, "prefix", None) or ""

    def __call__(self, text, **generate_args):
        inputs = self.tokenizer(self.prefix + text, return_tensors="pt")
        with torch.no_grad():
            ids = self.model.generate(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"],
                                      **{**self.defaults, **generate_args})
        return [{self.key: self.tokenizer.decode(ids[0], skip_special_tokens=True, clean_up_tokenization_spaces=False)}]


def pipeline(task, model=None):
    return Seq2SeqTask(task, model)

import hashlib
import hmac
import re
import pandas as pd

try:
    from natasha import Segmenter, NewsEmbedding, NewsNERTagger, Doc
    _SEGMENTER = Segmenter()
    _EMB = NewsEmbedding()
    _NER = NewsNERTagger(_EMB)
    HAS_NATASHA = True
except Exception:
    HAS_NATASHA = False

SECRET_SALT = b"kemgu_bi_lab8_secret_salt_2026"

def pseudonymize_id(raw_id: str) -> str:
    digest = hmac.new(SECRET_SALT, str(raw_id).encode("utf-8"), hashlib.sha256).hexdigest()
    return f"U-{digest[:10]}"

# Кастомные паттерны РФ (СНИЛС, Телефон РФ, Адрес, ФИО)
RE_SNILS = re.compile(r"\b\d{3}-\d{3}-\d{3}\s\d{2}\b")
RE_PHONE = re.compile(r"(?:\+7|8)[\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}")
RE_ADDRESS = re.compile(r"(?:г\.|с\.|пос\.|д\.|ул\.|пр\.|пер\.|ш\.|наб\.)\s*[А-ЯЁа-яё0-9\s\-\.]+,\s*д\.\s*\d+[А-Яа-я0-9/]*")
RE_FIO = re.compile(r"\b[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?\b")

def detect_pii_types(text: str) -> set:
    found = set()
    if RE_SNILS.search(text):
        found.add("RU_SNILS")
    if RE_PHONE.search(text):
        found.add("PHONE_NUMBER")
    if RE_ADDRESS.search(text):
        found.add("ADDRESS")
    if RE_FIO.search(text):
        found.add("PERSON")
    elif HAS_NATASHA:
        doc = Doc(text)
        doc.segment(_SEGMENTER)
        doc.tag_ner(_NER)
        for span in doc.spans:
            if span.type == "PER":
                found.add("PERSON")
            elif span.type == "LOC":
                found.add("ADDRESS")
    return found

def mask_pii_text(text: str) -> str:
    masked = RE_SNILS.sub("[MASKED_SNILS]", text)
    masked = RE_PHONE.sub("[MASKED_PHONE]", masked)
    masked = RE_ADDRESS.sub("[MASKED_ADDRESS]", masked)
    masked = RE_FIO.sub("[MASKED_PERSON]", masked)
    return masked

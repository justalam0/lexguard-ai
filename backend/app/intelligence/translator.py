"""English / Hindi plain-language explanation helper preserving numbers, qualifiers, and original quotes."""

from __future__ import annotations

import re

from app.retrieval.tokenizer import extract_numbers_and_currencies

_PHRASE_HI = {
    "Insufficient evidence in this document to answer this question.": (
        "इस प्रश्न का उत्तर देने के लिए इस दस्तावेज़ में पर्याप्त प्रमाण उपलब्ध नहीं हैं।"
    ),
    "Insufficient verified evidence in this document (unverified claims were dropped).": (
        "इस दस्तावेज़ से सत्यापित उत्तर नहीं मिल सका (असत्यापित दावे हटा दिए गए)।"
    ),
}

_TERM_NOTES_HI: dict[str, str] = {
    "lock-in": "लॉक-इन अवधि में पहले निकलने पर शेष महीनों का किराया देना पड़ सकता है या डिपॉजिट जब्त हो सकता है।",
    "security deposit": "सिक्योरिटी डिपॉजिट की राशि, कटौती नियम और रिफंड समय-सीमा की जांच करें।",
    "escalation": "किराए में वार्षिक वृद्धि प्रतिशत की पुष्टि करें।",
    "notice period": "नोटिस अवधि और बायआउट राशि की शर्तें मूल अंग्रेज़ी खंड से अवश्य मिलाएँ।",
    "non-compete": "भारतीय अनुबंध अधिनियम 1872 की धारा 27 के तहत रोजगार के बाद नॉन-कम्पीट शर्तों की कानूनी समीक्षा ज़रूरी है।",
    "bond": "ट्रेनिंग बॉन्ड और वसूली राशि की वैधता जांचें।",
    "room rent": "रूम रेंट सीमा से अधिक महंगा कमरा लेने पर कुल बिल में आनुपातिक कटौती हो सकती है।",
    "waiting period": "पूर्व-मौजूदा बीमारी (PED) या विशिष्ट बीमारियों के लिए प्रतीक्षा अवधि पूरी होने तक क्लेम नहीं मिलता।",
    "co-pay": "को-पेमेंट होने पर हर स्वीकृत क्लेम का तय प्रतिशत आपको स्वयं देना होगा।",
    "exclusion": "स्थायी अपवाद और कंज्यूमेबल खर्च बीमा कवर से बाहर हो सकते हैं।",
    "intimation": "क्लेम सूचना तय समय में न देने पर क्लेम में देरी या अस्वीकृति हो सकती है।",
}


def verify_translation_numbers(source_en: str, translated_hi: str) -> bool:
    en_nums = {re.sub(r"[^0-9.]", "", x) for x in extract_numbers_and_currencies(source_en)}
    hi_nums = {re.sub(r"[^0-9.]", "", x) for x in extract_numbers_and_currencies(translated_hi)}
    en_nums.discard("")
    return en_nums.issubset(hi_nums)


def to_hindi_explanation(text_en: str, *, context_key: str = "") -> str:
    """Generate a safe plain-Hindi explanation while keeping exact numbers and qualifiers intact."""
    if not text_en:
        return ""
    exact = _PHRASE_HI.get(text_en.strip())
    if exact:
        return exact

    notes: list[str] = []
    probe = f"{context_key} {text_en}".lower()
    for term, note in _TERM_NOTES_HI.items():
        if term in probe and note not in notes:
            notes.append(note)

    nums = sorted(extract_numbers_and_currencies(text_en))
    num_tag = f" (मुख्य संख्याएँ/मान: {', '.join(nums[:6])})" if nums else ""

    if notes:
        hi = " ".join(notes[:2]) + num_tag + " सटीक कानूनी अर्थ के लिए मूल अंग्रेज़ी उद्धरण देखें।"
    else:
        hi = f"सत्यापित सारांश (सटीक कानूनी शब्दावली के लिए मूल अंग्रेज़ी पाठ सुरक्षित है){num_tag}: {text_en}"

    if not verify_translation_numbers(text_en, hi):
        hi = f"{hi}\nमूल अंग्रेज़ी पाठ: {text_en}"
    return hi

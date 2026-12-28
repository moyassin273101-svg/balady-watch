"""User-facing Arabic is Modern Standard Arabic, not Egyptian colloquial (CLAUDE.md "Code
rules"): every Arabic string literal in the backend is scanned for common colloquial words
(ده، دي، مش، عشان، اتـ، بتاع، لسه، إزاي، هيـ ...). Docstrings and comments are not scanned.
"""
import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCANNED = ["app", "api", "workflows", "agents", "orchestrator", "cli.py", "cli_demo.py",
           "cli_console.py"]

DIACRITICS = re.compile(r"[ً-ْـ]")
WORD = re.compile(r"[ء-ي]+")
COLLOQUIAL = {
    "ده", "دي", "دا", "مش", "عشان", "علشان", "بتاع", "بتاعة", "بتاعت", "بتوع", "لسه", "لسا",
    "إزاي", "ازاي", "دلوقتي", "دلوقت", "مفيش", "مافيش", "كده", "كدا", "تاني", "تانية", "بس",
    "عايز", "عاوز", "حاجة", "ليك", "ليكي", "ليها", "ليه", "إيه", "ايه", "فين", "امتى", "إمتى",
    "زرار", "اللينك", "لينك", "شغال", "شغالة", "مستني", "مستنية", "محتاج", "محتاجة", "خلاص",
    "برضه", "بقى", "أكتر", "اكتر", "شوية", "مينفعش", "ماينفعش", "ملوش", "مالهاش", "مالوش",
    "لحد", "لازم", "اللي", "إللي", "غلط", "فاضي", "خلي", "خليه",
}
# Colloquial verb prefixes: "اتـ" (passive past: اتعيّنت، اتصعّدت), "هيـ" (future: هيتعاد),
# "بيـ"/"بتـ" + "ت" (present: بيتحقق، بتتاخد). Standard words that share the prefix are listed.
PREFIXES = re.compile(r"^(ات|هيت|هيب|هيق|بيت|بتت|ماا)")
# Whole words, not stems: "اتقفلت", "اتحوّل", "اتبعت" share stems with standard words.
STANDARD_WORDS = {
    "اتصال", "اتصالات", "اتصل", "اتجاه", "اتجاهات", "اتفاق", "اتفاقية", "اتفاقيات", "اتخاذ",
    "اتحاد", "اتباع", "اتساع", "اتهام", "اتضح", "اتسق", "اتكال", "بيت",
    "فاتورة", "الفاتورة",   # a leading ف that is part of the word, not the conjunction
}


def _docstrings(tree: ast.AST) -> set[int]:
    kinds = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    return {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, kinds) and n.body and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)}


def arabic_literals() -> list[tuple[str, int, str]]:
    files: list[Path] = []
    for name in SCANNED:
        path = ROOT / name
        files += [path] if path.is_file() else sorted(path.rglob("*.py"))
    found = []
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip = _docstrings(tree)
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                    and id(node) not in skip and WORD.search(node.value)):
                found.append((str(path.relative_to(ROOT)), node.lineno, node.value))
    return found


def colloquial_words(text: str) -> list[str]:
    hits = []
    for word in WORD.findall(DIACRITICS.sub("", text)):
        bare = word[1:] if word[:1] in "وف" and len(word) > 3 else word
        if word in COLLOQUIAL or bare in COLLOQUIAL:
            hits.append(word)
        elif PREFIXES.match(bare) and not {word, bare} & STANDARD_WORDS:
            hits.append(word)
    return hits


# One name per thing in user text (#51 note 7: "أحال الوكيل ... رفض الـ Agent" on one
# screen). The web says "الوكيل" (web/src/i18n/ar.json); so does the backend.
MIXED_TERMS = {"الـ Agent": "الوكيل", "الAgent": "الوكيل", "الـAgent": "الوكيل"}


def test_the_agent_is_called_alwakeel_in_user_text() -> None:
    bad = [f"{f}:{line}: {term} → {MIXED_TERMS[term]}" for f, line, text in arabic_literals()
           for term in MIXED_TERMS if term in text]
    assert not bad, "Use one term for the agent in user text:\n" + "\n".join(bad)


def test_no_colloquial_arabic_in_user_text() -> None:
    bad = [f"{f}:{line}: {', '.join(words)}"
           for f, line, text in arabic_literals() if (words := colloquial_words(text))]
    assert not bad, "Colloquial Arabic in user-facing text:\n" + "\n".join(bad)


@pytest.mark.parametrize("text", [
    "المهمة دي مش متعيّنة ليك", "اتعيّنت لك مهمة جديدة", "اللينك ده مش صحيح",
    "عشان تتعدّل", "التحقق هيتعاد", "الاعتمادات بتتاخد من الزرار", "لسه", "إزاي", "مااتعملتش",
    "حدّث الروبوت بتاع الحساب", "حاول تاني", "اتقفلت الصفحة", "اتحوّل",
    "اتبعت", "لازم تحدد",
])
def test_checker_catches_colloquial(text: str) -> None:
    assert colloquial_words(text)


@pytest.mark.parametrize("text", [
    "هذه المهمة غير مسندة إليك", "أُسندت إليك مهمة جديدة", "الرابط غير صالح",
    "لا يوجد اتصال بالخدمة", "تجاوزت حد الطلبات", "الملاحظة أطول من الحد المسموح",
    "هيئة الهلال الأحمر", "يجب اتخاذ القرار", "قراءة فاتورة السداد", "رقم الفاتورة",
])
def test_checker_allows_standard(text: str) -> None:
    assert not colloquial_words(text)

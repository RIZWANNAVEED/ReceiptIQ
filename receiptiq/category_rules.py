"""Validated literal rule configuration and local user-rule storage."""

import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

DEFAULTS = Path(__file__).with_name("category_defaults.json")
QUALITY_RULES = Path(__file__).with_name("category_quality_rules.json")
LOCAL_RULES = DEFAULTS.parents[1] / "data" / "category-rules.json"
MAX_RULES = 300
MAX_BYTES = 256_000
STORE_LOCK = Lock()

# Explicit aliases avoid changing arbitrary OCR text or stemming unrelated words.
ALIASES = {
    "note book": "notebook",
    "printerpaper": "printer paper",
    "basmatirice": "basmati rice",
    "apples": "apple",
    "notebooks": "notebook",
    "sneakers": "sneaker",
    "shoes": "shoe",
    "shirts": "shirt",
    "blue pens": "blue pen",
    "hrs": "hours",
}
ALIAS_PATTERN = re.compile(
    r"(?<!\w)(?:" + "|".join(map(re.escape, ALIASES)) + r")(?!\w)"
)


def normalize(text: str) -> str:
    """Fold case, punctuation and a bounded list of safe aliases for matching only."""
    folded = unicodedata.normalize("NFKC", text[:2048]).casefold()
    words = " ".join(re.findall(r"[^\W_]+", folded))
    return ALIAS_PATTERN.sub(lambda match: ALIASES[match[0]], words)


@dataclass(frozen=True)
class CategoryDefinition:
    id: str
    label: str
    description: str
    examples: str


@dataclass(frozen=True)
class CategoryRule:
    id: str
    category: str
    pattern: str
    match: str = "phrase"
    priority: int = 50
    merchant: str = ""
    exclusions: tuple[str, ...] = ()
    enabled: bool = True


def _read(path):
    with path.open("rb") as file:
        raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Rule configuration exceeds the size limit.")
    return json.loads(raw)


def validate_rules(payload, categories, *, custom=False) -> tuple[CategoryRule, ...]:
    if not isinstance(payload, list) or len(payload) > MAX_RULES:
        raise ValueError(f"Expected a list of at most {MAX_RULES} rules.")
    rules, ids = [], set()
    for data in payload:
        try:
            rule = CategoryRule(**data)
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid rule fields.") from exc
        if (
            not isinstance(rule.id, str)
            or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", rule.id)
            or rule.id in ids
            or rule.id.startswith("user.") != custom
            or not isinstance(rule.category, str)
            or rule.category not in categories
            or rule.match not in ("keyword", "phrase", "exact", "merchant")
            or type(rule.enabled) is not bool
            or type(rule.priority) is not int
            or not 0 <= rule.priority <= 100
        ):
            raise ValueError(
                "Invalid or repeated rule ID, category, match type, priority or enabled flag."
            )
        if not isinstance(rule.exclusions, (list, tuple)) or len(rule.exclusions) > 12:
            raise ValueError("Use up to 12 literal exclusions.")
        for term in (rule.pattern, rule.merchant, *rule.exclusions):
            if not isinstance(term, str) or len(term) > 120:
                raise ValueError("Rule terms must be text with at most 120 characters.")
        pattern = normalize(rule.pattern)
        if not pattern or (rule.match == "keyword" and len(pattern.split()) != 1):
            raise ValueError("Use nonempty patterns and one word for keyword rules.")
        if (rule.merchant and not normalize(rule.merchant)) or any(
            not normalize(x) for x in rule.exclusions
        ):
            raise ValueError("Merchant conditions and exclusions must contain words.")
        rules.append(
            CategoryRule(**{**asdict(rule), "exclusions": tuple(rule.exclusions)})
        )
        ids.add(rule.id)
    return tuple(rules)


@lru_cache(maxsize=1)
def defaults() -> tuple[tuple[CategoryDefinition, ...], tuple[CategoryRule, ...]]:
    data = _read(DEFAULTS)
    try:
        definitions = tuple(
            CategoryDefinition(**record) for record in data["categories"]
        )
    except (KeyError, TypeError) as exc:
        raise ValueError("Invalid category taxonomy.") from exc
    ids = {record.id for record in definitions}
    if (
        len(ids) != len(definitions)
        or "other" not in ids
        or len({record.label for record in definitions}) != len(definitions)
        or any(
            not re.fullmatch(r"[a-z][a-z_]*", record.id)
            or any(
                not isinstance(value, str) or not value.strip()
                for value in asdict(record).values()
            )
            for record in definitions
        )
    ):
        raise ValueError(
            "Taxonomy needs unique valid IDs and labels, descriptions, and an Other category."
        )
    return definitions, validate_rules(data["rules"], ids)


def labels() -> dict[str, str]:
    return {definition.id: definition.label for definition in defaults()[0]}


@lru_cache(maxsize=1)
def quality_rules() -> tuple[CategoryRule, ...]:
    return validate_rules(_read(QUALITY_RULES), labels())


def load_user_rules(path: Path = LOCAL_RULES) -> tuple[CategoryRule, ...]:
    try:
        return validate_rules(_read(path), labels(), custom=True)
    except FileNotFoundError:
        return ()


def save_user_rules(
    rules: tuple[CategoryRule, ...],
    expected: tuple[CategoryRule, ...],
    path: Path = LOCAL_RULES,
) -> None:
    """Validate and atomically replace only the local file, checking edits from other sessions."""
    raw = [asdict(rule) for rule in rules]
    validate_rules(raw, labels(), custom=True)
    encoded = json.dumps(raw, ensure_ascii=False, indent=2).encode("utf-8")
    if len(encoded) > MAX_BYTES:
        raise ValueError("Local rules exceed the file size limit.")
    with STORE_LOCK:
        if load_user_rules(path) != expected:
            raise ValueError("Local rules changed. Reload them before saving.")
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with NamedTemporaryFile(
                dir=path.parent, prefix="category-rules-", suffix=".tmp", delete=False
            ) as file:
                temp = Path(file.name)
                file.write(encoded)
            temp.replace(path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

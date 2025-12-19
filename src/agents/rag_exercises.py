from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Optional, Tuple


_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+", re.UNICODE)


def _project_root() -> str:
    # src/agents -> src -> project root
    return os.path.dirname(os.path.dirname(os.path.dirname(__file__)))


def _data_exercises_dir() -> str:
    return os.path.join(_project_root(), "data", "exercices")


def _iter_json_files() -> Iterable[str]:
    base = _data_exercises_dir()
    if not os.path.isdir(base):
        return []

    # Prefer the aggregated file to avoid duplicates.
    aggregated = os.path.join(base, "tous_exercices.json")
    if os.path.exists(aggregated):
        yield aggregated
        return

    for name in os.listdir(base):
        if name.lower().endswith(".json"):
            yield os.path.join(base, name)


def _normalize(text: str) -> str:
    if not text:
        return ""
    # Remove most LaTeX commands to improve overlap scoring
    text = re.sub(r"\\[A-Za-z]+", " ", text)
    return text.lower()


def _tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall(_normalize(text)))


@lru_cache(maxsize=1)
def load_all_exercises() -> List[Dict[str, Any]]:
    exercises: List[Dict[str, Any]] = []
    for path in _iter_json_files():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                exercises.extend([ex for ex in data if isinstance(ex, dict)])
        except Exception:
            # Best-effort: ignore malformed files
            continue
    return exercises


def find_exact_enonce(enonce: str, *, subject: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if not enonce:
        return None
    target = enonce.strip()
    for ex in load_all_exercises():
        if subject and ex.get("matiere") != subject:
            continue
        if str(ex.get("enonce", "")).strip() == target:
            return ex
    return None


def retrieve_exercises(
    query: str,
    *,
    subject: Optional[str] = None,
    k: int = 5,
) -> List[Dict[str, Any]]:
    """Very lightweight RAG retriever (set-overlap scoring).

    - Filters by subject when provided.
    - Scores by Jaccard overlap between query tokens and (mots_cles + enonce).
    """

    q_tokens = _tokens(query)
    if not q_tokens:
        return []

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for ex in load_all_exercises():
        if subject and ex.get("matiere") != subject:
            continue

        hay = f"{ex.get('mots_cles', '')} {ex.get('enonce', '')}"
        e_tokens = _tokens(hay)
        if not e_tokens:
            continue

        inter = len(q_tokens & e_tokens)
        union = len(q_tokens | e_tokens)
        score = (inter / union) if union else 0.0

        # Slight boost if query appears verbatim in keywords
        if query and query.lower() in str(ex.get("mots_cles", "")).lower():
            score += 0.05

        if score > 0:
            scored.append((score, ex))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [ex for _, ex in scored[: max(0, k)]]

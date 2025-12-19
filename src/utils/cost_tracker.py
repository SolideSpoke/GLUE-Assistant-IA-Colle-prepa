import csv
import hashlib
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional


@dataclass(frozen=True)
class UsageEvent:
    """Represents a single LLM API call event for cost tracking.
    
    Fields match the specification:
    - timestamp: horodatage précis de l'appel (ISO format)
    - scenario_id: identifiant du scénario en cours d'exécution
    - call_id: identifiant unique pour cet appel spécifique
    - model: nom et version du modèle utilisé
    - endpoint: endpoint ou service appelé (inference library)
    - prompt_text_hash: hash du texte du prompt (SHA256, optional)
    - prompt_tokens: nombre de tokens dans le prompt
    - completion_tokens: nombre de tokens dans la complétion
    - total_tokens: total de tokens
    - latency_ms: temps d'exécution de l'appel en millisecondes
    - status: statut de la réponse (success/error type)
    - notes: informations additionnelles
    """
    timestamp: str
    scenario_id: str
    call_id: str
    model: str
    endpoint: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_ms: int
    status: str
    notes: str = ""
    prompt_text_hash: Optional[str] = None


class CostTracker:
    """Append-only CSV logger for LLM API usage tracking.
    
    Logs all required fields per specification:
    timestamp, scenario_id, call_id, model, endpoint, prompt_tokens,
    completion_tokens, total_tokens, latency_ms, status, notes
    """

    DEFAULT_RELATIVE_PATH = os.path.join("logs", "costs.csv")
    
    # Class-level scenario_id that can be set for a test run
    _current_scenario_id: Optional[str] = None

    def __init__(self, csv_path: Optional[str] = None):
        self.csv_path = csv_path or self._default_csv_path()
        self._ensure_parent_dir()
        self._ensure_header()

    @classmethod
    def set_scenario_id(cls, scenario_id: str) -> None:
        """Set the current scenario ID for all subsequent logs."""
        cls._current_scenario_id = scenario_id

    @classmethod
    def get_scenario_id(cls) -> str:
        """Get the current scenario ID, or generate one if not set."""
        if cls._current_scenario_id is None:
            cls._current_scenario_id = f"scenario_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        return cls._current_scenario_id

    @staticmethod
    def generate_call_id() -> str:
        """Generate a unique call ID."""
        return str(uuid.uuid4())

    @staticmethod
    def hash_prompt(prompt: str) -> str:
        """Generate a SHA256 hash of the prompt text."""
        return hashlib.sha256(prompt.encode('utf-8')).hexdigest()[:16]

    def log(self, event: UsageEvent) -> None:
        """Log a usage event to the CSV file."""
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=self._fieldnames())
            writer.writerow(
                {
                    "timestamp": event.timestamp,
                    "scenario_id": event.scenario_id,
                    "call_id": event.call_id,
                    "model": event.model,
                    "endpoint": event.endpoint,
                    "prompt_text_hash": event.prompt_text_hash or "",
                    "prompt_tokens": event.prompt_tokens,
                    "completion_tokens": event.completion_tokens,
                    "total_tokens": event.total_tokens,
                    "latency_ms": event.latency_ms,
                    "status": event.status,
                    "notes": event.notes,
                }
            )

    @staticmethod
    def now_iso() -> str:
        """Return current UTC timestamp in ISO format."""
        return datetime.now(timezone.utc).isoformat()

    def _ensure_parent_dir(self) -> None:
        """Create the parent directory if it doesn't exist."""
        parent = os.path.dirname(self.csv_path)
        if parent:
            os.makedirs(parent, exist_ok=True)

    def _ensure_header(self) -> None:
        """Write CSV header if file is empty or doesn't exist."""
        if os.path.exists(self.csv_path) and os.path.getsize(self.csv_path) > 0:
            return
        with open(self.csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=self._fieldnames())
            writer.writeheader()

    @staticmethod
    def _fieldnames() -> list[str]:
        """Return the CSV column names as per specification."""
        return [
            "timestamp",
            "scenario_id",
            "call_id",
            "model",
            "endpoint",
            "prompt_text_hash",
            "prompt_tokens",
            "completion_tokens",
            "total_tokens",
            "latency_ms",
            "status",
            "notes",
        ]

    @classmethod
    def _default_csv_path(cls) -> str:
        """Return the default path for costs.csv relative to project root."""
        # src/utils -> src -> project root
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        return os.path.join(project_root, cls.DEFAULT_RELATIVE_PATH)


def safe_int(value: Any, default: int = 0) -> int:
    """Safely convert a value to int, returning default on failure."""
    try:
        return int(value)
    except Exception:
        return default

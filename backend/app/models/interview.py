from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


def _id(doc: dict) -> str:
    return str(doc.get("id") or doc.get("_id"))


@dataclass
class InterviewSession:
    id: str
    user_id: str
    purpose: str = "medical_history"
    status: str = "in_progress"
    current_category: str | None = None
    category_states: dict = field(default_factory=dict)
    collected_facts: list = field(default_factory=list)
    disclosure_gaps: list = field(default_factory=list)
    pending_question: dict | None = None
    started_at: datetime | None = None
    updated_at: datetime | None = None
    completed_at: datetime | None = None
    turns: list = field(default_factory=list)  # populated when needed

    @staticmethod
    def from_doc(doc: dict | None, turns: list | None = None) -> "InterviewSession | None":
        if not doc:
            return None
        return InterviewSession(
            id=_id(doc),
            user_id=str(doc["user_id"]),
            purpose=doc.get("purpose", "medical_history"),
            status=doc.get("status", "in_progress"),
            current_category=doc.get("current_category"),
            category_states=doc.get("category_states") or {},
            collected_facts=doc.get("collected_facts") or [],
            disclosure_gaps=doc.get("disclosure_gaps") or [],
            pending_question=doc.get("pending_question"),
            started_at=doc.get("started_at"),
            updated_at=doc.get("updated_at"),
            completed_at=doc.get("completed_at"),
            turns=turns or [],
        )


@dataclass
class InterviewTurn:
    id: str
    session_id: str
    turn_index: int
    question_text: str
    question_type: str = "SCREENING"
    category: str | None = None
    allow_image_upload: bool = False
    answer_text: str | None = None
    answered_at: datetime | None = None
    vision_reason: str | None = None
    vision_result: Any = None
    llm_raw_response: Any = None
    created_at: datetime | None = None

    @staticmethod
    def from_doc(doc: dict | None) -> "InterviewTurn | None":
        if not doc:
            return None
        return InterviewTurn(
            id=_id(doc),
            session_id=str(doc["session_id"]),
            turn_index=int(doc.get("turn_index", 0)),
            question_text=doc.get("question_text", ""),
            question_type=doc.get("question_type", "SCREENING"),
            category=doc.get("category"),
            allow_image_upload=bool(doc.get("allow_image_upload", False)),
            answer_text=doc.get("answer_text"),
            answered_at=doc.get("answered_at"),
            vision_reason=doc.get("vision_reason"),
            vision_result=doc.get("vision_result"),
            llm_raw_response=doc.get("llm_raw_response"),
            created_at=doc.get("created_at"),
        )


@dataclass
class EvidenceFile:
    id: str
    session_id: str
    turn_id: str | None
    uploaded_by_user_id: str
    original_name: str
    content_type: str
    size_bytes: int
    storage_path: str
    sha256: str | None = None
    created_at: datetime | None = None


@dataclass
class VisionFinding:
    id: str
    evidence_file_id: str
    session_id: str
    turn_id: str | None
    model: str
    status: str = "completed"
    extracted_items: Any = None
    item_explanations: Any = None
    real_world_reason: str | None = None
    raw_model_response: Any = None
    error: str | None = None
    created_at: datetime | None = None


@dataclass
class InterviewSummary:
    id: str
    session_id: str
    summary_json: dict = field(default_factory=dict)
    summary_text: str | None = None
    confirmed_by_user: bool = False
    created_at: datetime | None = None

    @staticmethod
    def from_doc(doc: dict | None) -> "InterviewSummary | None":
        if not doc:
            return None
        return InterviewSummary(
            id=_id(doc),
            session_id=str(doc["session_id"]),
            summary_json=doc.get("summary_json") or {},
            summary_text=doc.get("summary_text"),
            confirmed_by_user=bool(doc.get("confirmed_by_user", False)),
            created_at=doc.get("created_at"),
        )

from dataclasses import dataclass
from datetime import date, datetime


@dataclass
class UserProfile:
    id: str
    user_id: str
    date_of_birth: date | str
    gender: str
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @staticmethod
    def from_doc(doc: dict | None) -> "UserProfile | None":
        if not doc:
            return None
        dob = doc.get("date_of_birth")
        return UserProfile(
            id=str(doc.get("id") or doc.get("_id")),
            user_id=str(doc["user_id"]),
            date_of_birth=dob,
            gender=doc["gender"],
            created_at=doc.get("created_at"),
            updated_at=doc.get("updated_at"),
        )

    def to_doc(self) -> dict:
        dob = self.date_of_birth.isoformat() if hasattr(self.date_of_birth, "isoformat") else self.date_of_birth
        return {
            "id": self.id,
            "user_id": self.user_id,
            "date_of_birth": dob,
            "gender": self.gender,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

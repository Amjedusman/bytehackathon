from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class User:
    id: str
    email: str
    username: str
    name: str
    password_hash: str
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None
    profile: Any = None  # UserProfile or None

    @staticmethod
    def from_doc(doc: dict | None) -> "User | None":
        if not doc:
            return None
        return User(
            id=str(doc.get("id") or doc.get("_id")),
            email=doc["email"],
            username=doc["username"],
            name=doc["name"],
            password_hash=doc["password_hash"],
            is_active=doc.get("is_active", True),
            created_at=doc.get("created_at"),
            updated_at=doc.get("updated_at"),
            profile=doc.get("profile"),
        )

    def to_doc(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "username": self.username,
            "name": self.name,
            "password_hash": self.password_hash,
            "is_active": self.is_active,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

from dataclasses import dataclass
from datetime import datetime


@dataclass
class RefreshToken:
    id: str
    user_id: str
    token_hash: str
    expires_at: datetime
    revoked_at: datetime | None = None
    replaced_by_id: str | None = None
    created_at: datetime | None = None
    user_agent: str | None = None
    ip_address: str | None = None

    @staticmethod
    def from_doc(doc: dict | None) -> "RefreshToken | None":
        if not doc:
            return None
        return RefreshToken(
            id=str(doc.get("id") or doc.get("_id")),
            user_id=str(doc["user_id"]),
            token_hash=doc["token_hash"],
            expires_at=doc["expires_at"],
            revoked_at=doc.get("revoked_at"),
            replaced_by_id=str(doc["replaced_by_id"]) if doc.get("replaced_by_id") else None,
            created_at=doc.get("created_at"),
            user_agent=doc.get("user_agent"),
            ip_address=doc.get("ip_address"),
        )

    def to_doc(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "token_hash": self.token_hash,
            "expires_at": self.expires_at,
            "revoked_at": self.revoked_at,
            "replaced_by_id": self.replaced_by_id,
            "created_at": self.created_at,
            "user_agent": self.user_agent,
            "ip_address": self.ip_address,
        }

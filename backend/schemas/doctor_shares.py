from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, model_validator

Category = Literal["basic", "labs", "prescriptions", "history", "timeline", "comparison", "trends", "documents"]


class CreateShare(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_id: UUID
    permissions: list[Category] = Field(min_length=1, max_length=8)
    document_ids: list[UUID] = Field(default_factory=list, max_length=20)
    duration: Literal[15, 30, 60, 120] = 120
    authorized: StrictBool

    @model_validator(mode="after")
    def validate_selection(self):
        if not self.authorized:
            raise ValueError("Authorization required")
        if len(set(self.permissions)) != len(self.permissions):
            raise ValueError("Duplicate sharing permission")
        if ("documents" in self.permissions) != bool(self.document_ids):
            raise ValueError("Select original documents explicitly")
        return self


class ShareToken(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: SecretStr


class Preview(ShareToken):
    document_id: UUID

"""Request/response models. Pydantic rejects anything that doesn't match."""
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

USERNAME_PATTERN = r"^[A-Za-z0-9_.-]{3,32}$"
PASSWORD_MIN = 12
PASSWORD_MAX = 128   # upper bound stops huge inputs from tying up the hasher

Role = Literal["admin", "viewer"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class LoginIn(_Strict):
    username: str = Field(pattern=USERNAME_PATTERN)
    password: str = Field(min_length=1, max_length=PASSWORD_MAX)


class PasswordChangeIn(_Strict):
    current_password: str = Field(min_length=1, max_length=PASSWORD_MAX)
    new_password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)

    @model_validator(mode="after")
    def _differs(self):
        if self.new_password == self.current_password:
            raise ValueError("New password must be different from the current one")
        return self


class UserCreateIn(_Strict):
    username: str = Field(pattern=USERNAME_PATTERN)
    password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)
    role: Role = "viewer"

    @model_validator(mode="after")
    def _not_username(self):
        if self.username.lower() in self.password.lower():
            raise ValueError("Password must not contain the username")
        return self


class UserUpdateIn(_Strict):
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)
    unlock: bool | None = None     # clear a login lockout


MediaKind = Literal["photo", "video"]


class MediaOut(BaseModel):
    id: uuid.UUID
    kind: MediaKind
    status: Literal["processing", "ready", "failed"]
    captured_at: datetime
    size_bytes: int
    duration_seconds: float | None
    device_name: str
    event_id: uuid.UUID
    url: str                      # file URL (auth-protected)
    poster_url: str | None = None  # for videos: the event's photo


class MediaPage(BaseModel):
    items: list[MediaOut]
    next_before: datetime | None   # pass as ?before= to get the next page


class MediaSummary(BaseModel):
    photos: int
    videos: int
    last_event_at: datetime | None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    role: Role
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None
    locked_until: datetime | None

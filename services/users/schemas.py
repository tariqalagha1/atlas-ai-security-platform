"""Pydantic schemas for User Service."""

from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    """Request body for creating a user."""

    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    name: str = Field(..., min_length=1, max_length=128)
    role: str = Field(default="user")
    org_id: Optional[str] = None


class UserUpdate(BaseModel):
    """Request body for updating a user."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    role: Optional[str] = None
    org_id: Optional[str] = None
    is_active: Optional[bool] = None


class UserResponse(BaseModel):
    """Public user data."""

    id: str
    email: str
    name: str
    role: str
    org_id: Optional[str] = None
    is_active: bool
    created_at: str
    updated_at: str


class UserListResponse(BaseModel):
    """List of users."""

    users: list[UserResponse]
    total: int

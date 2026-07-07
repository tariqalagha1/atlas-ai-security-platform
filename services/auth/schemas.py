"""Pydantic schemas for Auth Service requests and responses."""

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    """Request body for user registration."""

    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    name: str = Field(..., min_length=1, max_length=128)


class LoginRequest(BaseModel):
    """Request body for user login."""

    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    """Request body for token refresh."""

    refresh_token: str


class LogoutRequest(BaseModel):
    """Request body for logout."""

    access_token: str


class TokenResponse(BaseModel):
    """Response containing access and refresh tokens."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserResponse(BaseModel):
    """Public user data returned in responses."""

    id: str
    email: str
    name: str
    role: str


class RegisterResponse(BaseModel):
    """Response after successful registration."""

    user: UserResponse
    tokens: TokenResponse


class ErrorResponse(BaseModel):
    """Standard error response."""

    detail: str
    error_code: str | None = None

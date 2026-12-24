from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

McpScopeType = Literal["read", "read write"]


class McpSettingsUpdate(BaseModel):
    enabled: bool | None = None
    read_only: bool | None = None


class McpTokenCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    scope: McpScopeType = "read write"

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Token name cannot be empty")
        return cleaned


class McpTokenOut(BaseModel):
    id: uuid.UUID
    name: str
    token_prefix: str
    token_type: str
    scope: str
    client_id: str | None = None
    last_used_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime


class McpTokenCreateOut(BaseModel):
    token: str
    item: McpTokenOut


class McpOAuthClientOut(BaseModel):
    client_id: str
    client_name: str
    redirect_uris: list[str]
    active_tokens_count: int
    last_used_at: datetime | None = None
    created_at: datetime


class McpSettingsOut(BaseModel):
    mcp_url: str
    enabled: bool
    read_only: bool
    personal_tokens: list[McpTokenOut]
    oauth_clients: list[McpOAuthClientOut]


class OAuthRegisterRequest(BaseModel):
    client_name: str = Field(default="MCP Client", min_length=1, max_length=200)
    redirect_uris: list[str] = Field(..., min_length=1, max_length=10)
    grant_types: list[str] | None = None
    response_types: list[str] | None = None
    token_endpoint_auth_method: str = Field(default="none")


class OAuthRegisterResponse(BaseModel):
    client_id: str
    client_secret: str | None = None
    client_name: str
    redirect_uris: list[str]
    grant_types: list[str]
    response_types: list[str]
    token_endpoint_auth_method: str
    client_id_issued_at: int


class OAuthConsentInfoOut(BaseModel):
    client_id: str
    client_name: str
    redirect_host: str
    scope: str
    read_only_mode: bool
    mcp_enabled: bool


class OAuthConsentDecisionIn(BaseModel):
    consent_token: str = Field(..., min_length=1)
    scope: McpScopeType | None = None


class OAuthConsentDecisionOut(BaseModel):
    redirect_url: str

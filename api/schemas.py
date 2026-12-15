from pydantic import BaseModel, Field, field_validator


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("E-mail inválido")
        return value

    @field_validator("password")
    @classmethod
    def password_byte_limit(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("A senha deve ter até 72 bytes em UTF-8")
        return value


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: str
    refresh_token: str


class RunRequest(BaseModel):
    # Orquestração completa com parâmetros aprovados no pipeline.json.
    notify_email: bool = True


class RunResponse(BaseModel):
    id: str
    status: str
    requested_at: str
    summary: dict = Field(default_factory=dict)

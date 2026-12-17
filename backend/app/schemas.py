from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Description = Annotated[str, StringConstraints(max_length=500)]
Status = Literal["active", "disabled"]


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @model_validator(mode="after")
    def reject_null_fields(self) -> Self:
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("字段不能为 null")
        return self


class CreateContainer(RequestBody):
    name: Name
    title: Name | None = None
    description: Description = ""


class UpdateContainer(RequestBody):
    name: Name | None = None
    title: Name | None = None
    description: Description | None = None
    status: Status | None = None

    @model_validator(mode="after")
    def require_changes(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("至少提供一个可修改的字段")
        return self


class ContainerView(BaseModel):
    id: int
    code: str
    name: str
    title: str
    description: str
    status: Status
    has_qr_image: bool
    qr_updated_at: str | None
    current_qr_image_url: str | None
    public_url: str
    entry_qr_url: str
    created_at: str
    updated_at: str


class ContainerPage(BaseModel):
    items: list[ContainerView]
    page: int
    page_size: int
    total: int


class PublicContainer(BaseModel):
    code: str
    title: str
    description: str
    status: Status
    display_state: Literal["available", "empty", "disabled"]
    qr_image_url: str | None
    qr_updated_at: str | None

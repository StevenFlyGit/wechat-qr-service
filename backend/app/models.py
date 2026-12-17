from sqlalchemy import CheckConstraint, Text, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

MAX_ID = 9007199254740991


class Base(DeclarativeBase):
    pass


class Container(Base):
    __tablename__ = "qr_container"
    __table_args__ = (
        CheckConstraint(f"id BETWEEN 1 AND {MAX_ID}"),
        CheckConstraint("length(name) BETWEEN 1 AND 100"),
        CheckConstraint("length(title) BETWEEN 1 AND 100"),
        CheckConstraint("length(description) <= 500"),
        CheckConstraint("status IN ('active', 'disabled')"),
        CheckConstraint("(qr_image_path IS NULL) = (qr_updated_at IS NULL)"),
        CheckConstraint("deleted_at IS NULL OR qr_image_path IS NULL"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default=text("''"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'active'"))
    qr_image_path: Mapped[str | None] = mapped_column(Text)
    qr_updated_at: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[str] = mapped_column(Text)
    deleted_at: Mapped[str | None] = mapped_column(Text)

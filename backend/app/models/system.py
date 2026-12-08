from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now

JSON_DOCUMENT = JSON().with_variant(JSONB(), "postgresql")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = {"schema": "system"}

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    shop_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    user_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String, nullable=False)
    entity_type: Mapped[str] = mapped_column(String, nullable=False)
    entity_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    occurred_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    details: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)


class SystemSetting(Base):
    __tablename__ = "system_settings"
    __table_args__ = {"schema": "system"}

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    setting_key: Mapped[str] = mapped_column(String, nullable=False)
    setting_value: Mapped[dict] = mapped_column(JSON_DOCUMENT, nullable=False)
    updated_by: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)

import uuid
import datetime

from sqlalchemy import Column, String, DateTime, Boolean
from sqlalchemy.dialects.postgresql import UUID

from app.database.database import db
from base_model import Base


class KccMember(Base, db.Model):
    """
    Represents a verified Karen Country Club membership record.

    This table is the AUTHORITATIVE source for KCC membership
    numbers. It is populated via the Admin bulk-import endpoint
    (POST /admin/import-roster) using an Excel/CSV upload.

    Purpose in the consent flow:
      - A PARENT user sets their kcc_id on their profile
      - The consent system validates that kcc_id exists here
        and is_active=True before treating them as a verified guardian
      - Students reference guardian_kcc_id in PendingApproval

    Expected Excel columns for bulk import:
        MemberNumber, FullName, Phone, Email
    """

    __tablename__ = 'kcc_members'

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # KCC membership number — unique identifier e.g. 'KCC-1042'
    member_number = Column(
        String(20),
        unique=True,
        nullable=False,
        index=True
    )

    full_name = Column(String(150), nullable=False)
    phone_number = Column(String(20), nullable=True)
    email = Column(String(120), nullable=True, index=True)

    # Whether this membership is current and active
    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(
        DateTime, default=datetime.datetime.utcnow, nullable=False
    )
    updated_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow,
        nullable=False
    )

    def to_dict(self) -> dict:
        return {
            'id'           : str(self.id),
            'member_number': self.member_number,
            'full_name'    : self.full_name,
            'phone_number' : self.phone_number,
            'email'        : self.email,
            'is_active'    : self.is_active,
            'created_at'   : self.created_at.isoformat(),
            'updated_at'   : self.updated_at.isoformat(),
        }

    def __repr__(self):
        return f'<KccMember {self.member_number} | {self.full_name}>'
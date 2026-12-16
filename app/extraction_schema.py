# Schema definitions for document extraction, including entities, events, and evidence.
from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class EntityType(str, Enum):
    PERSON = "person"
    ORGANIZATION = "organization"
    OFFICE = "office"
    EMAIL = "email"
    PROPERTY = "property"
    UTILITY = "utility"
    CONTRACT = "contract"
    PROTOCOL = "protocol"
    ORDER = "order"
    DOCUMENT = "document"
    OTHER = "other"


class EventType(str, Enum):
    REQUEST = "request"
    RESPONSE = "response"
    COMMUNICATION = "communication"
    DOCUMENT_SENT = "document_sent"
    DOCUMENT_RECEIVED = "document_received"
    PAYMENT_REQUESTED = "payment_requested"
    PAYMENT_CONFIRMED = "payment_confirmed"
    ACTIVATION = "activation"
    TERMINATION = "termination"
    ACCEPTANCE_RECEIPT = "acceptance_receipt"
    DELIVERY_RECEIPT = "delivery_receipt"
    OTHER = "other"


class EventStatus(str, Enum):
    COMPLETED = "completed"
    PLANNED = "planned"
    REQUESTED = "requested"
    REPORTED = "reported"
    UNKNOWN = "unknown"


class Evidence(BaseModel):
    document_id: int = Field(
        description="ID documento PostgreSQL"
    )
    quote: str = Field(
        min_length=1,
        description="Citazione testuale della fonte"
    )


class ExtractedEntity(BaseModel):
    type: EntityType
    name: str = Field(min_length=1)
    normalized_name: str | None = None
    identifiers: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(
        default_factory=list
    )


class ExtractedEvent(BaseModel):
    type: EventType
    status: EventStatus                     # consente di distinguere un evento avvenuto, da uno previsto, richiesto, ...
    description: str = Field(min_length=1)

    # Contentono di fissare una data per l'evento, con precisione variabile (giorno, mese, anno, ecc.)
    event_date: datetime | None = None
    date_precision: Literal[
        "datetime", "date", "month", "year", "unknown"
    ] = "unknown"

    actor: str | None = None
    target: str | None = None

    # Ci permette di collegare eventi collegati alla stessa pratica
    related_identifiers: list[str] = Field(
        default_factory=list
    )

    # Colleva ogni entità ed evento ad un documento postgres e ad una citazione testuale della fonte
    evidence: list[Evidence] = Field(
        default_factory=list
    )


class DocumentExtraction(BaseModel):
    document_id: int
    pec_id: str

    entities: list[ExtractedEntity] = Field(
        default_factory=list
    )

    events: list[ExtractedEvent] = Field(
        default_factory=list
    )

    warnings: list[str] = Field(
        default_factory=list
    )

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key


@dataclass(frozen=True)
class MessageRecord:
    session_id: str
    user_id: str
    role: str
    content: str
    timestamp_ms: int


class SessionStore(ABC):
    """Abstract session persistence layer (DynamoDB in AWS, in-memory for local/unit tests)."""

    @abstractmethod
    def append_message(
        self, session_id: str, user_id: str, role: str, content: str
    ) -> MessageRecord:
        raise NotImplementedError

    @abstractmethod
    def list_messages(self, session_id: str, limit: int = 20) -> list[MessageRecord]:
        raise NotImplementedError


class InMemorySessionStore(SessionStore):
    """Lightweight local store for development and unit testing without DynamoDB."""

    def __init__(self) -> None:
        self._sessions: dict[str, list[MessageRecord]] = {}

    def append_message(
        self, session_id: str, user_id: str, role: str, content: str
    ) -> MessageRecord:
        record = MessageRecord(
            session_id=session_id,
            user_id=user_id,
            role=role,
            content=content,
            timestamp_ms=int(time.time() * 1000),
        )
        self._sessions.setdefault(session_id, []).append(record)
        return record

    def list_messages(self, session_id: str, limit: int = 20) -> list[MessageRecord]:
        return self._sessions.get(session_id, [])[-limit:]


class DynamoDBSessionStore(SessionStore):
    """Single-table DynamoDB session store.

    Key schema:
      - PK: SESSION#<session_id>
      - SK: MSG#<timestamp_ms>#<role>
      - GSI1PK: USER#<user_id>
      - GSI1SK: SESSION#<session_id>#<timestamp_ms>
      - expires_at: Unix epoch seconds (DynamoDB TTL)
    """

    def __init__(self, table_name: str, region_name: str, ttl_days: int = 30) -> None:
        self._table = boto3.resource("dynamodb", region_name=region_name).Table(table_name)
        self._ttl_seconds = ttl_days * 86400

    def append_message(
        self, session_id: str, user_id: str, role: str, content: str
    ) -> MessageRecord:
        now_ms = int(time.time() * 1000)
        expires_at = int(time.time()) + self._ttl_seconds
        item: dict[str, Any] = {
            "PK": f"SESSION#{session_id}",
            "SK": f"MSG#{now_ms:013d}#{role}",
            "GSI1PK": f"USER#{user_id}",
            "GSI1SK": f"SESSION#{session_id}#{now_ms:013d}",
            "session_id": session_id,
            "user_id": user_id,
            "role": role,
            "content": content,
            "timestamp_ms": now_ms,
            "expires_at": expires_at,
        }
        self._table.put_item(Item=item)
        return MessageRecord(
            session_id=session_id,
            user_id=user_id,
            role=role,
            content=content,
            timestamp_ms=now_ms,
        )

    def list_messages(self, session_id: str, limit: int = 20) -> list[MessageRecord]:
        response = self._table.query(
            KeyConditionExpression=Key("PK").eq(f"SESSION#{session_id}")
            & Key("SK").begins_with("MSG#"),
            ScanIndexForward=False,
            Limit=limit,
        )
        items = list(reversed(response.get("Items", [])))
        return [
            MessageRecord(
                session_id=str(item["session_id"]),
                user_id=str(item["user_id"]),
                role=str(item["role"]),
                content=str(item["content"]),
                timestamp_ms=int(item["timestamp_ms"]),
            )
            for item in items
        ]

"""SQLite persistence for conversations and their messages."""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.schemas import AskResponse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE_NAME = "chat_history.sqlite3"


class ConversationNotFoundError(LookupError):
    """The requested conversation does not exist."""


class ConversationStoreUnavailableError(RuntimeError):
    """Conversation history could not be read or written."""


class ConversationStore:
    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection: sqlite3.Connection | None = None
        try:
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(str(self.database_path), timeout=5.0)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 5000")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL
                        REFERENCES conversations(id) ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    sources_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            with connection:
                yield connection
        except (OSError, sqlite3.Error) as error:
            raise ConversationStoreUnavailableError(
                f"Unable to access conversation history at "
                f"{self.database_path}: {error}"
            ) from error
        finally:
            if connection is not None:
                connection.close()

    @staticmethod
    def _timestamp() -> str:
        return (
            datetime.now(timezone.utc)
            .isoformat(timespec="microseconds")
            .replace("+00:00", "Z")
        )

    @staticmethod
    def _conversation_summary(row: sqlite3.Row) -> dict[str, str]:
        return {
            "id": row["id"],
            "title": row["title"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _message(row: sqlite3.Row) -> dict[str, Any]:
        try:
            sources = json.loads(row["sources_json"])
        except json.JSONDecodeError as error:
            raise ConversationStoreUnavailableError(
                f"Stored source metadata is invalid for message {row['id']}."
            ) from error
        if not isinstance(sources, list):
            raise ConversationStoreUnavailableError(
                f"Stored source metadata is invalid for message {row['id']}."
            )
        return {
            "id": row["id"],
            "role": row["role"],
            "content": row["content"],
            "sources": sources,
            "created_at": row["created_at"],
        }

    def create_conversation(self) -> dict[str, str]:
        conversation_id = str(uuid.uuid4())
        timestamp = self._timestamp()
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO conversations (id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (conversation_id, "New Chat", timestamp, timestamp),
            )
            row = connection.execute(
                "SELECT * FROM conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()
            if row is None:
                raise ConversationStoreUnavailableError(
                    "Created conversation could not be loaded."
                )
            return self._conversation_summary(row)

    def list_conversations(self) -> list[dict[str, str]]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM conversations
                ORDER BY updated_at DESC, created_at DESC
                """
            ).fetchall()
            return [self._conversation_summary(row) for row in rows]

    def get_conversation(self, conversation_id: str) -> dict[str, Any]:
        with self._connection() as connection:
            conversation = connection.execute(
                "SELECT * FROM conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()
            if conversation is None:
                raise ConversationNotFoundError(conversation_id)
            message_rows = connection.execute(
                """
                SELECT * FROM messages
                WHERE conversation_id = ?
                ORDER BY rowid
                """,
                (conversation_id,),
            ).fetchall()
            result: dict[str, Any] = self._conversation_summary(conversation)
            result["messages"] = [self._message(row) for row in message_rows]
            return result

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM conversations WHERE id = ?",
                (conversation_id,),
            )
            return cursor.rowcount > 0

    def save_exchange(
        self,
        conversation_id: str,
        question: str,
        answer: AskResponse,
    ) -> dict[str, Any]:
        timestamp = self._timestamp()
        user_message_id = str(uuid.uuid4())
        assistant_message_id = str(uuid.uuid4())
        answer_sources = [source.model_dump() for source in answer.sources]
        with self._connection() as connection:
            conversation = connection.execute(
                "SELECT * FROM conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()
            if conversation is None:
                raise ConversationNotFoundError(conversation_id)

            message_count = connection.execute(
                "SELECT COUNT(*) FROM messages WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()[0]
            title = conversation["title"]
            if message_count == 0:
                title = question if len(question) <= 80 else question[:77].rstrip() + "..."
            connection.execute(
                """
                UPDATE conversations SET title = ?, updated_at = ?
                WHERE id = ?
                """,
                (title, timestamp, conversation_id),
            )
            connection.execute(
                """
                INSERT INTO messages
                    (id, conversation_id, role, content, sources_json, created_at)
                VALUES (?, ?, 'user', ?, '[]', ?)
                """,
                (user_message_id, conversation_id, question, timestamp),
            )
            connection.execute(
                """
                INSERT INTO messages
                    (id, conversation_id, role, content, sources_json, created_at)
                VALUES (?, ?, 'assistant', ?, ?, ?)
                """,
                (
                    assistant_message_id,
                    conversation_id,
                    answer.answer,
                    json.dumps(answer_sources),
                    timestamp,
                ),
            )
            return {
                "conversation_id": conversation_id,
                "title": title,
                "user_message": {
                    "id": user_message_id,
                    "role": "user",
                    "content": question,
                    "sources": [],
                    "created_at": timestamp,
                },
                "assistant_message": {
                    "id": assistant_message_id,
                    "role": "assistant",
                    "content": answer.answer,
                    "sources": answer_sources,
                    "created_at": timestamp,
                },
            }


def load_conversation_store() -> ConversationStore:
    storage_dir_value = os.environ.get("STORAGE_DIR", "")
    storage_dir = Path(storage_dir_value) if storage_dir_value else PROJECT_ROOT / "storage"
    if not storage_dir.is_absolute():
        storage_dir = PROJECT_ROOT / storage_dir

    database_value = os.environ.get("CHAT_HISTORY_DB_PATH", "")
    database_path = (
        Path(database_value)
        if database_value
        else storage_dir / DEFAULT_DATABASE_NAME
    )
    if not database_path.is_absolute():
        database_path = PROJECT_ROOT / database_path
    return ConversationStore(database_path)

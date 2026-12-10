import tempfile
import unittest
from pathlib import Path

from backend.conversations import (
    ConversationNotFoundError,
    ConversationStore,
)
from backend.schemas import AskResponse


class ConversationStoreTests(unittest.TestCase):
    def test_exchange_persists_across_store_instances_with_sources(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "history.sqlite3"
            first_store = ConversationStore(database_path)
            conversation = first_store.create_conversation()
            answer = AskResponse(
                answer="The book supports this answer.",
                sources=[
                    {
                        "section": "1.1 Introduction",
                        "page": 1,
                        "type": "text",
                        "label": "p0001-e0001",
                    }
                ],
            )

            exchange = first_store.save_exchange(
                conversation["id"],
                "What does the book say?",
                answer,
            )
            reopened = ConversationStore(database_path).get_conversation(
                conversation["id"]
            )

        self.assertEqual(exchange["title"], "What does the book say?")
        self.assertEqual(
            [message["role"] for message in reopened["messages"]],
            ["user", "assistant"],
        )
        self.assertEqual(reopened["messages"][0]["sources"], [])
        self.assertEqual(
            reopened["messages"][1]["sources"],
            [
                {
                    "section": "1.1 Introduction",
                    "page": 1,
                    "type": "text",
                    "label": "p0001-e0001",
                }
            ],
        )

    def test_new_conversations_have_distinct_ids_and_delete_removes_messages(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            store = ConversationStore(Path(temporary_directory) / "history.sqlite3")
            first = store.create_conversation()
            second = store.create_conversation()
            store.save_exchange(
                first["id"],
                "Question",
                AskResponse(answer="Answer", sources=[]),
            )

            self.assertNotEqual(first["id"], second["id"])
            self.assertTrue(store.delete_conversation(first["id"]))
            self.assertFalse(store.delete_conversation(first["id"]))
            with self.assertRaises(ConversationNotFoundError):
                store.get_conversation(first["id"])
            self.assertEqual([item["id"] for item in store.list_conversations()], [second["id"]])

    def test_first_question_title_is_truncated_to_eighty_characters(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            store = ConversationStore(Path(temporary_directory) / "history.sqlite3")
            conversation = store.create_conversation()
            question = "q" * 100

            exchange = store.save_exchange(
                conversation["id"],
                question,
                AskResponse(answer="Answer", sources=[]),
            )

        self.assertEqual(len(exchange["title"]), 80)
        self.assertTrue(exchange["title"].endswith("..."))


if __name__ == "__main__":
    unittest.main()

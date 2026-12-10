import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from ai_engine.answer_generation import AnswerGenerationError
from backend.conversations import ConversationStore
from backend.main import create_app
from backend.schemas import AskRequest, AskSource
from backend.service import (
    IndexUnavailableError,
    OllamaUnavailableError,
    QuestionAnswerService,
    RetrievalUnavailableError,
    load_question_answer_service,
)


VALID_RESPONSE = {
    "answer": "The book explains this concept.",
    "sources": [
        {
            "section": "1.1 Introduction",
            "page": 1,
            "type": "text",
            "label": "p0001-e0001",
        }
    ],
}


class FakeService:
    def __init__(self, response=None, error=None):
        self.response = response if response is not None else VALID_RESPONSE
        self.error = error
        self.questions = []
        self.closed = False

    def ask(self, question):
        self.questions.append(question)
        if self.error is not None:
            raise self.error
        return self.response

    def close(self):
        self.closed = True


class ApiTests(unittest.TestCase):
    def test_post_ask_obeys_exact_json_contract(self):
        service = FakeService()
        app = create_app(service_loader=lambda: service)

        with TestClient(app) as client:
            response = client.post("/ask", json={"question": "  What is this?  "})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/json")
        self.assertEqual(response.json(), VALID_RESPONSE)
        self.assertEqual(service.questions, ["What is this?"])
        self.assertTrue(service.closed)
        self.assertEqual(set(response.json()), {"answer", "sources"})
        self.assertEqual(
            set(response.json()["sources"][0]),
            {"section", "page", "type", "label"},
        )

    def test_empty_or_malformed_questions_receive_422(self):
        app = create_app(service_loader=lambda: FakeService())
        with TestClient(app) as client:
            empty = client.post("/ask", json={"question": "  "})
            missing = client.post("/ask", json={})
            extra = client.post(
                "/ask",
                json={"question": "What is this?", "history": []},
            )

        self.assertEqual(empty.status_code, 422)
        self.assertEqual(missing.status_code, 422)
        self.assertEqual(extra.status_code, 422)

    def test_response_source_metadata_is_validated(self):
        invalid_sources = [
            {"section": "1.1", "page": 0, "type": "text", "label": "p1"},
            {"section": "1.1", "page": 1, "type": "model", "label": "p1"},
            {"section": "1.1", "page": 1, "type": "text", "label": "  "},
            {"section": "  ", "page": 1, "type": "text", "label": "p1"},
        ]
        for source in invalid_sources:
            with self.subTest(source=source):
                app = create_app(
                    service_loader=lambda source=source: FakeService(
                        response={"answer": "Supported.", "sources": [source]}
                    )
                )
                with TestClient(app) as client:
                    response = client.post("/ask", json={"question": "What?"})
                self.assertEqual(response.status_code, 502)
                self.assertIn("invalid answer or source metadata", response.json()["detail"])

    def test_index_unavailability_returns_clear_503_error(self):
        def unavailable_loader():
            raise IndexUnavailableError("vector index manifest is missing")

        app = create_app(service_loader=unavailable_loader)
        with TestClient(app) as client:
            ask_response = client.post("/ask", json={"question": "What?"})
            health_response = client.get("/health")

        self.assertEqual(ask_response.status_code, 503)
        self.assertIn("vector index manifest is missing", ask_response.json()["detail"])
        self.assertEqual(health_response.status_code, 503)
        self.assertIn("Search index unavailable", health_response.json()["detail"])

    def test_ollama_and_retrieval_failures_return_clear_503_errors(self):
        for error in (
            OllamaUnavailableError("local Ollama answer service failed"),
            RetrievalUnavailableError("hybrid retrieval failed"),
        ):
            with self.subTest(error=error):
                app = create_app(
                    service_loader=lambda error=error: FakeService(error=error)
                )
                with TestClient(app) as client:
                    response = client.post("/ask", json={"question": "What?"})
                self.assertEqual(response.status_code, 503)
                self.assertIn(str(error), response.json()["detail"])

    def test_invalid_answer_model_output_returns_502(self):
        app = create_app(
            service_loader=lambda: FakeService(
                error=AnswerGenerationError("Ollama returned malformed JSON")
            )
        )
        with TestClient(app) as client:
            response = client.post("/ask", json={"question": "What?"})

        self.assertEqual(response.status_code, 502)
        self.assertIn("malformed JSON", response.json()["detail"])

    def test_health_reports_ready_when_index_service_loads(self):
        app = create_app(service_loader=lambda: FakeService())
        with TestClient(app) as client:
            response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ready"})

    def test_service_connects_retrieval_assessment_and_answer_generation(self):
        vector_index = Mock()
        bm25_index = Mock()
        validator = Mock()
        canonical_elements = {"source-id": {"element_id": "source-id"}}
        candidates = [{"chunk_id": "text-p0001-e0001"}]
        assessment = {"sufficient": False}
        expected = {"answer": "I don't know.", "sources": []}
        validator.assess.return_value = assessment
        service = QuestionAnswerService(
            vector_index=vector_index,
            bm25_index=bm25_index,
            validator=validator,
            canonical_elements=canonical_elements,
            embedding_model="nomic-embed-text:v1.5",
            ollama_base_url="http://localhost:11434",
            chat_model="qwen2.5:3b",
        )

        with (
            patch("backend.service.retrieve_hybrid", return_value=candidates) as retrieve,
            patch("backend.service.answer_question", return_value=expected) as answer,
        ):
            result = service.ask("What does the book say?")

        self.assertEqual(result, expected)
        retrieve.assert_called_once()
        validator.assess.assert_called_once_with("What does the book say?", candidates)
        answer.assert_called_once_with(
            question="What does the book say?",
            evidence_assessment=assessment,
            canonical_elements=canonical_elements,
            base_url="http://localhost:11434",
            model_name="qwen2.5:3b",
        )

    def test_missing_index_files_are_reported_by_service_loader(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch.dict(
                "os.environ",
                {"STORAGE_DIR": temporary_directory},
                clear=False,
            ):
                with self.assertRaisesRegex(IndexUnavailableError, "chunks.json"):
                    load_question_answer_service()

    def test_pydantic_schemas_reject_invalid_source_types_and_pages(self):
        with self.assertRaises(ValueError):
            AskRequest(question="  ")
        with self.assertRaises(ValueError):
            AskSource(section="1.1", page=0, type="text", label="p1")
        with self.assertRaises(ValueError):
            AskSource(section="1.1", page=1, type="image", label="p1")

    def test_conversation_crud_and_ask_persist_messages_without_sending_history(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "history.sqlite3"
            service = FakeService()
            app = create_app(
                service_loader=lambda: service,
                conversation_store_loader=lambda: ConversationStore(database_path),
            )

            with TestClient(app) as client:
                first = client.post("/conversations")
                second = client.post("/conversations")
                self.assertEqual(first.status_code, 201)
                self.assertEqual(first.json()["title"], "New Chat")
                self.assertNotEqual(first.json()["id"], second.json()["id"])

                first_id = first.json()["id"]
                initial = client.get(f"/conversations/{first_id}")
                self.assertEqual(initial.status_code, 200)
                self.assertEqual(initial.json()["messages"], [])

                exchange = client.post(
                    f"/conversations/{first_id}/ask",
                    json={"question": "What does the book explain?"},
                )
                self.assertEqual(exchange.status_code, 200)
                self.assertEqual(
                    exchange.json()["user_message"]["role"],
                    "user",
                )
                self.assertEqual(
                    exchange.json()["assistant_message"]["sources"],
                    VALID_RESPONSE["sources"],
                )
                self.assertEqual(
                    service.questions,
                    ["What does the book explain?"],
                )

                follow_up = client.post(
                    f"/conversations/{first_id}/ask",
                    json={"question": "Tell me more."},
                )
                self.assertEqual(follow_up.status_code, 200)
                self.assertEqual(
                    service.questions,
                    ["What does the book explain?", "Tell me more."],
                )

                detail = client.get(f"/conversations/{first_id}")
                self.assertEqual(detail.status_code, 200)
                self.assertEqual(detail.json()["title"], "What does the book explain?")
                self.assertEqual(len(detail.json()["messages"]), 4)

                listed = client.get("/conversations")
                self.assertEqual(len(listed.json()["conversations"]), 2)
                deleted = client.delete(f"/conversations/{first_id}")
                self.assertEqual(deleted.status_code, 204)
                self.assertEqual(client.get(f"/conversations/{first_id}").status_code, 404)

    def test_conversation_history_survives_api_restart(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "history.sqlite3"
            first_app = create_app(
                service_loader=lambda: FakeService(),
                conversation_store_loader=lambda: ConversationStore(database_path),
            )
            with TestClient(first_app) as client:
                conversation = client.post("/conversations").json()
                response = client.post(
                    f"/conversations/{conversation['id']}/ask",
                    json={"question": "What is supported?"},
                )
                self.assertEqual(response.status_code, 200)

            second_app = create_app(
                service_loader=lambda: FakeService(),
                conversation_store_loader=lambda: ConversationStore(database_path),
            )
            with TestClient(second_app) as client:
                loaded = client.get(f"/conversations/{conversation['id']}")

        self.assertEqual(loaded.status_code, 200)
        self.assertEqual(
            [message["role"] for message in loaded.json()["messages"]],
            ["user", "assistant"],
        )

    def test_missing_conversation_and_failed_answer_do_not_save_messages(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "history.sqlite3"
            service = FakeService(error=OllamaUnavailableError("Ollama unavailable"))
            app = create_app(
                service_loader=lambda: service,
                conversation_store_loader=lambda: ConversationStore(database_path),
            )

            with TestClient(app) as client:
                missing = client.post(
                    "/conversations/missing/ask",
                    json={"question": "What?"},
                )
                conversation = client.post("/conversations").json()
                failed = client.post(
                    f"/conversations/{conversation['id']}/ask",
                    json={"question": "What?"},
                )
                detail = client.get(f"/conversations/{conversation['id']}")

        self.assertEqual(missing.status_code, 404)
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(detail.json()["messages"], [])
        self.assertEqual(service.questions, ["What?"])

    def test_missing_conversation_is_reported_before_loading_the_answer_service(self):
        service_loads = []

        def unavailable_service_loader():
            service_loads.append(True)
            raise IndexUnavailableError("index unavailable")

        with tempfile.TemporaryDirectory() as temporary_directory:
            app = create_app(
                service_loader=unavailable_service_loader,
                conversation_store_loader=lambda: ConversationStore(
                    Path(temporary_directory) / "history.sqlite3"
                ),
            )
            with TestClient(app) as client:
                response = client.post(
                    "/conversations/missing/ask",
                    json={"question": "What?"},
                )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(service_loads, [])


if __name__ == "__main__":
    unittest.main()

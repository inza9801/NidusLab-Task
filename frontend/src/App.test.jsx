import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "./api";
import App from "./App";

vi.mock("./api", () => ({
  askInConversation: vi.fn(),
  createConversation: vi.fn(),
  deleteConversation: vi.fn(),
  listConversations: vi.fn(),
  loadConversation: vi.fn(),
  loadSourceDetails: vi.fn(),
  sourcePreviewUrl: vi.fn(() => "/api/source-preview"),
}));

vi.mock("./components/PdfViewer", () => ({
  default: ({ pageNumber, bbox }) => (
    <div
      data-testid="pdf-viewer"
      data-page={pageNumber}
      data-bbox={bbox ? bbox.join(",") : ""}
    />
  ),
}));

const oldConversation = {
  id: "old-id",
  title: "Earlier question",
  created_at: "2026-01-02T10:00:00Z",
  updated_at: "2026-01-02T10:00:00Z",
};

const savedMessage = {
  id: "saved-message",
  role: "assistant",
  content: "A saved answer from the book.",
  sources: [],
  created_at: "2026-01-02T10:01:00Z",
};

const selectedSource = {
  section: "1.2 Data, Features and Targets",
  page: 6,
  type: "table",
  label: "1.2.1",
};

const sourceDetails = {
  ...selectedSource,
  bbox: [55, 420, 440, 520],
  preview_available: true,
};

function conversationDetail(overrides = {}) {
  return {
    ...oldConversation,
    messages: [savedMessage],
    ...overrides,
  };
}

function exchange(overrides = {}) {
  return {
    conversation_id: "new-id",
    title: "What is in this table?",
    user_message: {
      id: "user-message",
      role: "user",
      content: "What is in this table?",
      sources: [],
      created_at: "2026-01-02T10:02:00Z",
    },
    assistant_message: {
      id: "assistant-message",
      role: "assistant",
      content: "The table contains the toy housing dataset.",
      sources: [selectedSource],
      created_at: "2026-01-02T10:02:01Z",
    },
    ...overrides,
  };
}

describe("chat experience", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.listConversations).mockResolvedValue([]);
    vi.mocked(api.createConversation).mockResolvedValue({
      ...oldConversation,
      id: "new-id",
      title: "New Chat",
    });
    vi.mocked(api.loadConversation).mockResolvedValue(conversationDetail());
    vi.mocked(api.askInConversation).mockResolvedValue(exchange());
    vi.mocked(api.loadSourceDetails).mockResolvedValue(sourceDetails);
  });

  it("creates a fresh chat and reloads a saved conversation", async () => {
    const user = userEvent.setup();
    vi.mocked(api.listConversations).mockResolvedValue([oldConversation]);
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "New chat" }));
    await waitFor(() => expect(api.createConversation).toHaveBeenCalledOnce());
    expect(screen.getByText("Your new chat is ready.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Earlier question" }));
    expect(await screen.findByText("A saved answer from the book.")).toBeInTheDocument();
    expect(api.loadConversation).toHaveBeenCalledWith("old-id");
    expect(api.createConversation).toHaveBeenCalledOnce();
  });

  it("confirms a suggested question and focuses the composer", async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(
      await screen.findByRole("button", { name: "01 What is machine learning?" }),
    );

    const composer = screen.getByRole("textbox", {
      name: "Ask a question about the book",
    });
    expect(composer).toHaveValue("What is machine learning?");
    expect(composer).toHaveFocus();
    expect(screen.getByText("Question added to the composer. Review it, then ask."))
      .toBeInTheDocument();
  });

  it("exposes the desktop panel resize controls", async () => {
    render(<App />);

    expect(await screen.findByRole("button", {
      name: "Resize history and chat panels",
    })).toBeInTheDocument();
    expect(screen.getByRole("button", {
      name: "Resize chat and PDF viewer panels",
    })).toBeInTheDocument();
    expect(screen.getByRole("button", {
      name: "Resize PDF and source preview height",
    })).toBeInTheDocument();
  });

  it("shows visible processing stages while the answer is pending", async () => {
    const user = userEvent.setup();
    let resolveAnswer;
    vi.mocked(api.askInConversation).mockReturnValue(
      new Promise((resolve) => {
        resolveAnswer = resolve;
      }),
    );
    render(<App />);

    const composer = await screen.findByRole("textbox", {
      name: "Ask a question about the book",
    });
    await user.type(composer, "What is supervised learning?");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    await waitFor(() =>
      expect(api.askInConversation).toHaveBeenCalledWith(
        "new-id",
        "What is supervised learning?",
      ),
    );
    expect(
      await screen.findByText(
        "Searching the book and preparing a grounded answer...",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send question" })).toBeDisabled();

    resolveAnswer(exchange());
  });

  it("asks the API and a source click navigates to its cited page", async () => {
    const user = userEvent.setup();
    render(<App />);
    const composer = await screen.findByRole("textbox", {
      name: "Ask a question about the book",
    });
    await user.type(composer, "What is in this table?");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(await screen.findByText("The table contains the toy housing dataset."))
      .toBeInTheDocument();
    expect(api.askInConversation).toHaveBeenCalledWith("new-id", "What is in this table?");

    await user.click(screen.getByRole("button", { name: /1\.2\.1 p\. 6/i }));
    await waitFor(() => expect(api.loadSourceDetails).toHaveBeenCalledWith(selectedSource));
    expect(screen.getByTestId("pdf-viewer")).toHaveAttribute("data-page", "6");
    expect(screen.getByTestId("pdf-viewer")).toHaveAttribute(
      "data-bbox",
      "55,420,440,520",
    );
    expect(
      screen.getByRole("img", { name: "table 1.2.1 preview" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Source opened on PDF page 6.")).toBeInTheDocument();
  });

  it("keeps the typed question and explains API errors so the user can retry", async () => {
    const user = userEvent.setup();
    vi.mocked(api.askInConversation).mockRejectedValue(
      new Error("The local API could not be reached."),
    );
    render(<App />);
    const composer = await screen.findByRole("textbox", {
      name: "Ask a question about the book",
    });
    await user.type(composer, "Can you help me?");
    await user.click(screen.getByRole("button", { name: "Send question" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The local API could not be reached.",
    );
    expect(composer).toHaveValue("Can you help me?");
  });

  it("shows a clear message when history cannot be loaded", async () => {
    vi.mocked(api.listConversations).mockRejectedValue(
      new Error("Conversation history unavailable."),
    );
    render(<App />);

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Conversation history unavailable.",
    );
  });
});

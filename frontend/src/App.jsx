import {
  BookOpen,
  Check,
  CircleHelp,
  FileText,
  LoaderCircle,
  Menu,
  MessageCircle,
  Plus,
  RefreshCw,
  Send,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

import {
  askInConversation,
  createConversation,
  deleteConversation,
  listConversations,
  loadConversation,
  loadSourceDetails,
  sourcePreviewUrl,
} from "./api";
import PdfViewer from "./components/PdfViewer";
function messageTime(value) {
  return new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function App() {
  const [conversations, setConversations] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [isLoadingHistory, setIsLoadingHistory] = useState(true);
  const [isLoadingConversation, setIsLoadingConversation] = useState(false);
  const [isCreatingConversation, setIsCreatingConversation] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [processingStage, setProcessingStage] = useState("Retrieving relevant passages...");
  const [historyWidth, setHistoryWidth] = useState(() => {
    const saved = Number(window.localStorage?.getItem("niduslab-history-width"));
    return saved >= 220 && saved <= 360 ? saved : 252;
  });
  const [readerWidth, setReaderWidth] = useState(() => {
    const saved = Number(window.localStorage?.getItem("niduslab-reader-width"));
    return saved >= 340 && saved <= 650 ? saved : 390;
  });
  const [previewHeight, setPreviewHeight] = useState(() => {
    const saved = Number(window.localStorage?.getItem("niduslab-preview-height-v2"));
    return saved >= 140 && saved <= 900 ? saved : 210;
  });
  const [isResizing, setIsResizing] = useState(false);
  const [error, setError] = useState(null);
  const [historyError, setHistoryError] = useState(null);
  const [statusMessage, setStatusMessage] = useState("Ready when you are.");
  const [selectedSource, setSelectedSource] = useState(null);
  const [sourceDetails, setSourceDetails] = useState(null);
  const [sourceMessage, setSourceMessage] = useState(null);
  const [isLoadingSource, setIsLoadingSource] = useState(false);
  const [pageNumber, setPageNumber] = useState(1);
  const [mobilePanel, setMobilePanel] = useState(null);
  const historyRequestId = useRef(0);
  const sourceRequestId = useRef(0);
  const chatEndRef = useRef(null);
  const questionInputRef = useRef(null);
  const conversationIdRef = useRef(null);

  const activeConversation = conversations.find(
    (conversation) => conversation.id === conversationId,
  );

  useEffect(() => {
    conversationIdRef.current = conversationId;
  }, [conversationId]);

  const refreshHistory = useCallback(async () => {
    const items = await listConversations();
    setConversations(items);
    setHistoryError(null);
  }, []);
  const handleViewerLoadError = useCallback((message) => {
    setSourceMessage(message);
  }, []);
  const handlePdfPageChange = useCallback((page) => {
    setPageNumber(page);
    setStatusMessage(`PDF page ${page} is open.`);
  }, []);

  function chooseSuggestion(suggestedQuestion) {
    setQuestion(suggestedQuestion);
    setError(null);
    setStatusMessage("Question added to the composer. Review it, then ask.");
    questionInputRef.current?.focus();
  }

  useEffect(() => {
    let active = true;
    setIsLoadingHistory(true);
    listConversations()
      .then((items) => {
        if (active) {
          setConversations(items);
          setHistoryError(null);
        }
      })
      .catch((cause) => {
        if (active) {
          setHistoryError(
            cause instanceof Error ? cause.message : "Conversation history could not be loaded.",
          );
        }
      })
      .finally(() => {
        if (active) {
          setIsLoadingHistory(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const chatEnd = chatEndRef.current;
    if (typeof chatEnd?.scrollIntoView === "function") {
      chatEnd.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [messages, isSending]);

  async function startNewChat() {
    if (isCreatingConversation) return;
    setIsCreatingConversation(true);
    setError(null);
    setStatusMessage("Creating a fresh conversation...");
    try {
      const conversation = await createConversation();
      setConversations((items) => [conversation, ...items]);
      conversationIdRef.current = conversation.id;
      setConversationId(conversation.id);
      setMessages([]);
      setSelectedSource(null);
      setSourceDetails(null);
      setSourceMessage(null);
      setQuestion("");
      setMobilePanel(null);
      setStatusMessage("Your new chat is ready.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "A new chat could not be created.");
      setStatusMessage("Your draft is safe. Please try again.");
    } finally {
      setIsCreatingConversation(false);
    }
  }

  async function openConversation(id) {
    const requestId = ++historyRequestId.current;
    conversationIdRef.current = id;
    setConversationId(id);
    setMessages([]);
    setError(null);
    setSelectedSource(null);
    setSourceDetails(null);
    setSourceMessage(null);
    setIsLoadingConversation(true);
    setStatusMessage("Opening your saved conversation...");
    setMobilePanel(null);

    try {
      const conversation = await loadConversation(id);
      if (requestId !== historyRequestId.current) return;
      setMessages(conversation.messages);
      setConversations((items) =>
        items.map((item) =>
          item.id === conversation.id
            ? {
                id: conversation.id,
                title: conversation.title,
                created_at: conversation.created_at,
                updated_at: conversation.updated_at,
              }
            : item,
        ),
      );
      setStatusMessage("Conversation loaded. Your history is ready.");
    } catch (cause) {
      if (requestId === historyRequestId.current) {
        setError(
          cause instanceof Error ? cause.message : "This conversation could not be opened.",
        );
        setStatusMessage("Your other conversations are still available.");
      }
    } finally {
      if (requestId === historyRequestId.current) {
        setIsLoadingConversation(false);
      }
    }
  }

  async function removeConversation(event, id) {
    event.stopPropagation();
    setError(null);
    setStatusMessage("Deleting conversation...");
    try {
      await deleteConversation(id);
      setConversations((items) => items.filter((item) => item.id !== id));
      if (conversationIdRef.current === id) {
        conversationIdRef.current = null;
        setConversationId(null);
        setMessages([]);
        setSelectedSource(null);
        setSourceDetails(null);
      }
      setStatusMessage("Conversation deleted.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Conversation could not be deleted.");
    }
  }

  async function submitQuestion(event) {
    event.preventDefault();
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion || isSending || isCreatingConversation) return;

    setIsSending(true);
    setProcessingStage("Retrieving relevant passages...");
    setStatusMessage("Searching the book and preparing a grounded answer...");
    const validationTimer = window.setTimeout(() => {
      setProcessingStage("Checking evidence and citations...");
      setStatusMessage("Retrieval complete. Checking whether the book supports your question...");
    }, 650);
    const generationTimer = window.setTimeout(() => {
      setProcessingStage("Generating the grounded response...");
      setStatusMessage("Evidence checked. Preparing the answer...");
    }, 1800);
    setError(null);
    let targetConversationId = conversationIdRef.current;

    try {
      if (!targetConversationId) {
        const conversation = await createConversation();
        targetConversationId = conversation.id;
        conversationIdRef.current = conversation.id;
        setConversationId(conversation.id);
        setConversations((items) => [conversation, ...items]);
      }

      const exchange = await askInConversation(targetConversationId, trimmedQuestion);
      if (conversationIdRef.current === targetConversationId) {
        setMessages((items) => [
          ...items,
          exchange.user_message,
          exchange.assistant_message,
        ]);
        setQuestion("");
        setStatusMessage(
          exchange.assistant_message.sources.length
            ? "Answer ready. Select a source to inspect the page."
            : "Answer ready. The book did not provide supporting sources.",
        );
      }
      try {
        await refreshHistory();
      } catch {
        setHistoryError("The answer was saved, but the history list could not be refreshed.");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Your question could not be answered.");
      setStatusMessage("Your question is still in the composer. You can retry.");
    } finally {
      window.clearTimeout(validationTimer);
      window.clearTimeout(generationTimer);
      setIsSending(false);
    }
  }

  function onComposerKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  async function openSource(source) {
    const requestId = ++sourceRequestId.current;
    setSelectedSource(source);
    setPageNumber(source.page);
    setStatusMessage(
      `Opening ${source.type} ${source.label} on page ${source.page}...`,
    );
    setSourceDetails(null);
    setSourceMessage(null);
    setIsLoadingSource(true);
    setMobilePanel("reader");

    try {
      const details = await loadSourceDetails(source);
      if (requestId === sourceRequestId.current) {
        setSourceDetails(details);
        setStatusMessage(`Source opened on PDF page ${source.page}.`);
        if (!details.preview_available) {
          setSourceMessage("This source has no separate image preview; the page is open above.");
        }
      }
    } catch (cause) {
      if (requestId === sourceRequestId.current) {
        setStatusMessage(`PDF page ${source.page} is open; source details are unavailable.`);
        setSourceMessage(
          cause instanceof Error
            ? "The PDF page is open, but extra source details are unavailable."
            : "The PDF page is open, but its source preview could not be loaded.",
        );
      }
    } finally {
      if (requestId === sourceRequestId.current) {
        setIsLoadingSource(false);
      }
    }
  }

  function beginHorizontalResize(event, side) {
    if (window.matchMedia("(max-width: 1030px)").matches) return;
    event.preventDefault();
    setIsResizing(true);
    const shell = event.currentTarget.closest(".app-shell");
    const shellRect = shell?.getBoundingClientRect();
    if (!shellRect) return;

    document.body.classList.add("is-resizing");
    let nextHistoryWidth = historyWidth;
    let nextReaderWidth = readerWidth;
    const move = (pointerEvent) => {
      if (side === "history") {
        nextHistoryWidth = Math.round(
          Math.max(220, Math.min(360, pointerEvent.clientX - shellRect.left)),
        );
        setHistoryWidth(nextHistoryWidth);
      } else {
        nextReaderWidth = Math.round(
          Math.max(340, Math.min(650, shellRect.right - pointerEvent.clientX)),
        );
        setReaderWidth(nextReaderWidth);
      }
    };
    const stop = () => {
      document.body.classList.remove("is-resizing");
      setIsResizing(false);
      window.localStorage?.setItem("niduslab-history-width", String(nextHistoryWidth));
      window.localStorage?.setItem("niduslab-reader-width", String(nextReaderWidth));
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", stop);
    };
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", stop, { once: true });
  }

  function beginVerticalResize(event) {
    if (window.matchMedia("(max-width: 1030px)").matches) return;
    event.preventDefault();
    setIsResizing(true);
    const reader = event.currentTarget.closest(".reader-panel");
    const readerRect = reader?.getBoundingClientRect();
    if (!readerRect) return;
    const resizeHandleHeight = event.currentTarget.getBoundingClientRect().height || 8;

    document.body.classList.add("is-resizing");
    document.body.classList.add("is-resizing-preview");
    let nextPreviewHeight = previewHeight;
    const move = (pointerEvent) => {
      const readerHeaderHeight =
        reader.querySelector(".reader-header")?.getBoundingClientRect().height ?? 72;
      const pdfToolbarHeight =
        reader.querySelector(".pdf-toolbar")?.getBoundingClientRect().height ?? 48;
      const maxPreviewHeight = Math.min(
        900,
        Math.round(readerRect.height - readerHeaderHeight - pdfToolbarHeight - resizeHandleHeight - 48),
      );
      nextPreviewHeight = Math.round(
        Math.max(140, Math.min(maxPreviewHeight, readerRect.bottom - pointerEvent.clientY)),
      );
      setPreviewHeight(nextPreviewHeight);
    };
    const stop = () => {
      document.body.classList.remove("is-resizing");
      document.body.classList.remove("is-resizing-preview");
      setIsResizing(false);
      window.localStorage?.setItem("niduslab-preview-height-v2", String(nextPreviewHeight));
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerup", stop);
    };
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerup", stop, { once: true });
  }

  return (
    <div
      className={`app-shell ${isResizing ? "is-resizing" : ""}`}
      style={{
        gridTemplateColumns: `${historyWidth}px 6px minmax(420px, 1fr) 6px ${readerWidth}px`,
      }}
    >
      {mobilePanel && (
        <button
          aria-label="Close side panel"
          className="mobile-backdrop"
          onClick={() => setMobilePanel(null)}
        />
      )}

      <aside
        aria-label="Conversation history"
        className={`history-panel ${mobilePanel === "history" ? "is-mobile-open" : ""}`}
      >
        <div className="brand-lockup">
          <div className="brand-mark" aria-hidden="true">
            <BookOpen size={19} strokeWidth={2.2} />
          </div>
          <div>
            <p className="brand-name">NidusLab</p>
            <p className="brand-caption">BOOK CHAT</p>
          </div>
          <button
            aria-label="Close history"
            className="icon-button mobile-close"
            onClick={() => setMobilePanel(null)}
          >
            <X size={18} />
          </button>
        </div>

        <button
          className="new-chat-button"
          disabled={isCreatingConversation}
          onClick={() => void startNewChat()}
        >
          {isCreatingConversation ? (
            <LoaderCircle className="spin" size={18} />
          ) : (
            <Plus size={19} />
          )}
          <span>New chat</span>
        </button>

        <div className="history-heading">
          <span>YOUR CHATS</span>
          <button
            className="icon-button refresh-button"
            aria-label="Refresh conversation history"
            onClick={() => {
              setIsLoadingHistory(true);
              setStatusMessage("Refreshing conversation history...");
              void refreshHistory()
                .then(() => setStatusMessage("Conversation history is up to date."))
                .catch((cause) =>
                  setHistoryError(
                    cause instanceof Error ? cause.message : "History could not be refreshed.",
                  ),
                )
                .finally(() => setIsLoadingHistory(false));
            }}
          >
            <RefreshCw size={15} />
          </button>
        </div>

        <div className="conversation-list">
          {isLoadingHistory && conversations.length === 0 ? (
            <div className="quiet-state">
              <LoaderCircle className="spin" size={17} />
              <span>Loading your chats...</span>
            </div>
          ) : conversations.length === 0 ? (
            <div className="empty-history">
              <MessageCircle size={19} />
              <p>Your conversations will appear here.</p>
            </div>
          ) : (
            conversations.map((conversation) => (
              <div
                className={`conversation-row ${conversation.id === conversationId ? "is-active" : ""}`}
                key={conversation.id}
              >
                <button
                  className="conversation-select"
                  onClick={() => void openConversation(conversation.id)}
                  aria-current={conversation.id === conversationId ? "page" : undefined}
                >
                  <MessageCircle size={16} />
                  <span>{conversation.title}</span>
                </button>
                <button
                  aria-label={`Delete ${conversation.title}`}
                  className="icon-button delete-chat-button"
                  onClick={(event) => void removeConversation(event, conversation.id)}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))
          )}
        </div>

        <div className="sidebar-bottom">
          <div className="privacy-card">
            <div className="privacy-icon">
              <Check size={15} />
            </div>
            <div>
              <strong>Grounded in your book</strong>
              <span>Answers use this PDF only.</span>
            </div>
          </div>
          <div className="sidebar-footnote">
            <span className="online-dot" />
            <span>Local &amp; private</span>
            <CircleHelp size={15} />
          </div>
        </div>
      </aside>

      <button
        aria-label="Resize history and chat panels"
        className="panel-resizer panel-resizer-history"
        onPointerDown={(event) => beginHorizontalResize(event, "history")}
        type="button"
      />

      <main className="chat-panel">
        <header className="chat-header">
          <div className="mobile-header-actions">
            <button
              aria-label="Open conversation history"
              className="icon-button"
              onClick={() => setMobilePanel("history")}
            >
              <Menu size={19} />
            </button>
            <span className="mobile-brand">NidusLab</span>
            <button
              aria-label="Open PDF viewer"
              className="icon-button"
              onClick={() => setMobilePanel("reader")}
            >
              <BookOpen size={18} />
            </button>
          </div>
          <div className="chat-heading-copy">
            <p className="eyebrow">MACHINE LEARNING ESSENTIALS</p>
            <h1>{activeConversation?.title || "A thoughtful place to learn"}</h1>
          </div>
          <div className="book-assurance">
            <span className="assurance-check">
              <Check size={12} />
            </span>
            Answers grounded in the book
          </div>
        </header>

        {historyError && (
          <div className="history-alert" role="status">
            <span>{historyError}</span>
            <button
              className="icon-button"
              aria-label="Dismiss history message"
              onClick={() => setHistoryError(null)}
            >
              <X size={16} />
            </button>
          </div>
        )}

        <section aria-label="Chat messages" className="chat-scroll">
          {error && (
            <div className="error-banner" role="alert">
              <div className="error-symbol">!</div>
              <div>
                <strong>We couldn&apos;t complete that action.</strong>
                <p>{error}</p>
              </div>
              <button
                className="icon-button"
                aria-label="Dismiss error"
                onClick={() => setError(null)}
              >
                <X size={17} />
              </button>
            </div>
          )}

          {isLoadingConversation ? (
            <div className="conversation-loading">
              <div className="loading-orbit">
                <BookOpen size={23} />
              </div>
              <strong>Picking up where you left off</strong>
              <span>Your messages are loading securely.</span>
            </div>
          ) : messages.length === 0 ? (
            <div className="welcome-card">
              <div className="welcome-art" aria-hidden="true">
                <div className="art-sparkle sparkle-one"><Sparkles size={16} /></div>
                <div className="art-book">
                  <BookOpen size={33} strokeWidth={1.6} />
                </div>
                <div className="art-sparkle sparkle-two"><Sparkles size={12} /></div>
              </div>
              <p className="welcome-kicker">A CLEARER WAY TO EXPLORE</p>
              <h2>Curiosity, meet clarity.</h2>
              <p className="welcome-description">
                Ask about a concept, a formula, or a figure. Every answer is
                grounded in <em>Machine Learning Essentials</em> and linked
                back to its page.
              </p>
              <div className="suggestion-row" aria-label="Question suggestions">
                <button onClick={() => chooseSuggestion("What is machine learning?")}>
                  <span>01</span> What is machine learning?
                </button>
                <button
                  onClick={() =>
                    chooseSuggestion("How does the workflow use validation data?")
                  }
                >
                  <span>02</span> Explore the ML workflow
                </button>
                <button
                  onClick={() =>
                    chooseSuggestion("Explain the first table in the book.")
                  }
                >
                  <span>03</span> Walk me through a table
                </button>
              </div>
            </div>
          ) : (
            <div className="message-list">
              {messages.map((message) => (
                <article
                  className={`message ${message.role === "user" ? "message-user" : "message-assistant"}`}
                  key={message.id}
                >
                  <div className="message-avatar" aria-hidden="true">
                    {message.role === "user" ? (
                      <span>Y</span>
                    ) : (
                      <BookOpen size={17} />
                    )}
                  </div>
                  <div className="message-content">
                    <div className="message-meta">
                      <strong>{message.role === "user" ? "You" : "NidusLab"}</strong>
                      <time dateTime={message.created_at}>{messageTime(message.created_at)}</time>
                    </div>
                    <p className="message-text">{message.content}</p>
                    {message.role === "assistant" && message.sources.length > 0 && (
                      <div className="source-chips" aria-label="Answer sources">
                        <span className="source-label">FROM THE BOOK</span>
                        {message.sources.map((source, index) => (
                          <button
                            className={`source-chip ${selectedSource === source ? "is-selected" : ""}`}
                            key={`${source.type}-${source.page}-${source.label}-${index}`}
                            onClick={() => void openSource(source)}
                          >
                            <FileText size={13} />
                            <span>{source.label || source.section}</span>
                            <span className="source-page">p. {source.page}</span>
                          </button>
                        ))}
                      </div>
                    )}
                    {message.role === "assistant" && message.sources.length === 0 && (
                      <div className="abstention-note">
                        <CircleHelp size={14} />
                        <span>No supporting passage was found in the book.</span>
                      </div>
                    )}
                  </div>
                </article>
              ))}
              {isSending && (
                <div className="thinking-row" role="status">
                  <div className="message-avatar assistant-avatar">
                    <BookOpen size={17} />
                  </div>
                  <div className="thinking-bubble">
                    <span className="thinking-dots"><i /><i /><i /></span>
                    <span>{processingStage}</span>
                  </div>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>
          )}
        </section>

        <footer className="composer-wrap">
          <div aria-live="polite" className="status-line">
            <span className={`status-dot ${isSending ? "is-working" : ""}`} />
            <span>{statusMessage}</span>
          </div>
          <form className="composer" onSubmit={(event) => void submitQuestion(event)}>
            <textarea
              aria-label="Ask a question about the book"
              placeholder="Ask anything from the book..."
              rows={2}
              ref={questionInputRef}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={onComposerKeyDown}
              disabled={isSending || isCreatingConversation}
            />
            <div className="composer-tools">
              <span className="composer-hint">Only the book is used to answer</span>
              <button
                aria-label="Send question"
                className="send-button"
                disabled={!question.trim() || isSending || isCreatingConversation}
                type="submit"
              >
                {isSending ? (
                  <LoaderCircle className="spin" size={17} />
                ) : (
                  <Send size={17} />
                )}
                <span>{isSending ? "Working" : "Ask"}</span>
              </button>
            </div>
          </form>
          <p className="composer-disclaimer">
            Answers can be imperfect. Check the cited page for context.
          </p>
        </footer>
      </main>

      <button
        aria-label="Resize chat and PDF viewer panels"
        className="panel-resizer panel-resizer-reader"
        onPointerDown={(event) => beginHorizontalResize(event, "reader")}
        type="button"
      />

      <aside
        aria-label="PDF source viewer"
        className={`reader-panel ${mobilePanel === "reader" ? "is-mobile-open" : ""}`}
      >
        <div className="reader-header">
          <div className="reader-title">
            <div className="reader-icon"><BookOpen size={17} /></div>
            <div>
              <strong>Book viewer</strong>
              <span>Machine Learning Essentials</span>
            </div>
          </div>
          <div className="reader-header-actions">
            <button
              aria-label="Close PDF viewer"
              className="icon-button mobile-close"
              onClick={() => setMobilePanel(null)}
            >
              <X size={18} />
            </button>
            <span className="pdf-badge">PDF</span>
          </div>
        </div>

        <div className="pdf-viewer-region">
          <PdfViewer
            pageNumber={pageNumber}
            onPageChange={handlePdfPageChange}
            bbox={sourceDetails?.bbox ?? null}
            isLoadingSource={isLoadingSource}
            onLoadError={handleViewerLoadError}
          />
        </div>

        <button
          aria-label="Resize PDF and source preview height"
          className="panel-resizer panel-resizer-preview"
          onPointerDown={beginVerticalResize}
          type="button"
        />

        <section
          className="source-preview-panel"
          aria-live="polite"
          style={{ height: previewHeight, flexBasis: previewHeight }}
        >
          <div className="preview-heading">
            <div>
              <span className="eyebrow">SOURCE PREVIEW</span>
              <h2>{selectedSource ? selectedSource.label : "Explore a citation"}</h2>
            </div>
            {isLoadingSource && <LoaderCircle className="spin preview-spinner" size={18} />}
          </div>
          {selectedSource ? (
            <>
              <p className="preview-context">
                {selectedSource.section} <span>/</span> Page {selectedSource.page}
              </p>
              {sourceDetails?.preview_available ? (
                <img
                  alt={`${selectedSource.type} ${selectedSource.label} preview`}
                  className="source-preview-image"
                  src={sourcePreviewUrl(selectedSource)}
                />
              ) : (
                <div className="preview-empty">
                  <FileText size={20} />
                  <span>
                    {sourceMessage ||
                      "The cited page is open above. No separate image is attached to this source."}
                  </span>
                </div>
              )}
              {sourceMessage && sourceDetails?.preview_available && (
                <p className="preview-note">{sourceMessage}</p>
              )}
            </>
          ) : (
            <div className="preview-empty preview-empty-welcome">
              <div className="preview-empty-icon"><BookOpen size={17} /></div>
              <span>Select a citation in an answer to jump to its page and inspect the source.</span>
            </div>
          )}
        </section>
      </aside>

      <nav className="mobile-bottom-nav" aria-label="Mobile panels">
        <button
          className={mobilePanel === "history" ? "is-active" : ""}
          onClick={() => setMobilePanel(mobilePanel === "history" ? null : "history")}
        >
          <MessageCircle size={17} />
          <span>Chats</span>
        </button>
        <button
          className={!mobilePanel ? "is-active" : ""}
          onClick={() => setMobilePanel(null)}
        >
          <Sparkles size={17} />
          <span>Ask</span>
        </button>
        <button
          className={mobilePanel === "reader" ? "is-active" : ""}
          onClick={() => setMobilePanel(mobilePanel === "reader" ? null : "reader")}
        >
          <BookOpen size={17} />
          <span>Book</span>
        </button>
      </nav>
    </div>
  );
}

export default App;

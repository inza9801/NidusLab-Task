# AI usage and figure-description provenance

## Figure descriptions

- The figure-extraction script sends a cropped figure image and its caption to
  the configured local Ollama vision model, `qwen2.5vl:3b` by default.
- Extracted native PDF text and OCR text are not sent in the vision prompt.
  They are used after the model response for phrase comparison.
- The structured `description` is parsed from the response returned by Ollama.
  New runs retain that response in `raw_vision_response`.
- Earlier figure records have `raw_vision_response: null`. The earlier script
  explicitly discarded each response after parsing it. Those historical raw
  responses cannot be recovered, so the saved files alone cannot independently
  confirm the exact original model output for each record.
- Phrase comparison checks extracted text against the description and caption.
  It is a review aid, not semantic proof that a description is correct.

## Human-verified corrections

The following figure descriptions were corrected using visual review of their
stored crops and/or PDF page images: 1.5.1, 3.4.1, 4.1.1, 5.2.1, 5.3.1, 5.5.1,
7.1.1, 8.1.1, 9.1.1, and 9.3.1. These corrections are curated descriptions,
not preserved verbatim model responses.

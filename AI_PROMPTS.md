# Project prompts used

This file records the user-authored project requests from the conversation.
It excludes system/developer instructions and does not claim to be a complete
export of every chat message.

## Milestone 15 and evaluation

> Milestone 15 — optional streaming, evaluation, and submission docs  
> Copy this prompt only when the previous milestone is complete and committed.  
> Implement Milestone 15 only after the non-streaming application works.  
> Optional streaming:
> - keep POST /ask unchanged
> - add a separate conversation streaming endpoint if needed
> - finish retrieval and evidence validation before streaming generated tokens
> - include final sources in a completion event
> - persist the completed assistant answer and sources  
> Evaluation:
> - create at least 20 questions: minimum 4 each for text, tables, figures, calculations, and out-of-book
> - record expected answer, expected source, actual answer, source correctness, and pass/fail
> - document at least 3 failures/abstentions and their actual causes
> - measure retrieval recall@k, citation accuracy, answer correctness, abstention correctness, and latency where practical  
> Submission:
> - README.md setup and run instructions
> - ARCHITECTURE.md system/data-flow decisions
> - TEST_REPORT.md reproducible evaluation and failures
> - AI_USAGE.md honest disclosure of AI assistance
> Do not claim unrun tests passed. Do not fabricate benchmark numbers. Finish only these deliverables and provide a final checklist.  
> Definition of done: evaluation is reproducible and submission documents match actual implementation.  
> also let the user interactive or an visual to show that something is processing in the back from chat interface processing outlook, dont keep the user guessing is the chatbot working or not

Follow-up requests:

> everything is fine just implement milestone 15

> try again

## UI resizing and feedback

> okay good , now just a small change in ui, the height of box between the box of source previewer and pdf box should be adjustable, sometimes the fig/table is not shown fully , same the width between pdf-source and main chat box, history and chatbot  
> got it?  
> u can make sure by asking question if any confusion

> the cursor color is white while doing it, so it cant be seen, also the source viewer div should be pulled more above its not going

> more pulling is required for the div,

> no need go back

> do

> by pulling i meant height adjustable, keep the default low as before , like the first beggining ui one

## Retrieval quality and evaluation questions

> does the llm responded all your generated questions correctly?

> will it be a problem for my assessment?

> and table?

> how can this be solved

> do one thing, tune the full system for the tables and figures and formula, generate an embedding that can answer all possible questions , do we need better vision model for it? do it if so

> did u tune the embedding to answer correctly?

> but the system can now answer more questions compared to before?

## Repository setup and delivery

> now update readme for full proect setup, another file containing the ai prompts i used , and a git ignore(exclude all files that dont need just to run the project but keep the storage and also scripts also the chunking db, so the new setup used dont need to add these i.e ready to use app, keep tests if its better to keep

> do whatever it takes for the new user setup to use it readymade

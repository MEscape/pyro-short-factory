# Knowledge and retrieval

## Decision: no vector database now

The question was whether Pyro Studio needs semantic search over assets, products, references and past decisions. Today it does not:

- The data is small: a project has a few assets, one transcript of about 70 words, and a lexicon of four products. Exact and substring matching already finds everything an agent asks for (`search_assets`).
- Products are identified by their **verified names**, deliberately: a semantic match could attach the wrong product photo to a claim, which `docs/` rules forbid. `creative/lexicon.py` maps spoken aliases to a canonical name, a photo source and a creator, with the source recorded in the file.
- SQLite is already the store. This machine's SQLite 3.50.4 has FTS5 (checked), so full-text search over product notes, creative decisions and reference techniques needs no new dependency.

## Plan, in order, each step only when a measurable need appears

1. **Now:** structured records in files and SQLite; keyword search; the lexicon.
2. **When the shared asset library passes about 500 items:** SQLite FTS5 over name, credit, source, tags, and the AI-written description, with metadata filters (kind, origin, licence).
3. **When "find a similar product photo" or "find a similar scene" is a real request:** a local embedding table in SQLite (vectors as blobs, cosine search in NumPy) with the embedding model recorded per row, so embeddings can be replaced without losing the stored knowledge. Compare against LanceDB or Chroma only if that table becomes slow or filtering gets complicated; Qdrant is a server and not local-first.

## Knowledge layers and how they stay separate

| Layer | Where it lives today | Rule |
|---|---|---|
| Verified product facts and spellings | `creative/lexicon.py` (name, aliases, photo URL, creator) | every entry names its source; the speech decides which facts appear on screen, never the lexicon |
| Spoken facts | transcript in `project.json` | the only source for numbers on screen; QC fails an unspoken number |
| Reference techniques | `docs/REFERENCE_ANALYSIS.md` | general techniques are separated from creator-specific identity |
| Project decisions | `ops.jsonl`, plan cue `reason`, ledger | each AI change has an actor and a reason, and is reversible |
| Approved graphics | `library/components/` | only after a named person promotes a draft |
| Preferences | not built | see below |

## Not built yet

- **Creative profile learning** (typography, speeds, sounds learned from approvals and rejections). The data exists in the operation log (actor, reason, undo), but no learner uses it. When built, learning proposes changes and a person accepts them; it never rewrites global rules silently.
- A user interface to inspect, correct and delete stored knowledge. Today the knowledge is plain files in git, which is inspectable and revertible.
- Researching new products online. Fetching a product photo works for the four lexicon products; adding one is a code edit with a source.

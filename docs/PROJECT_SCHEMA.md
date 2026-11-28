# Project Schema (draft v0)

Status: draft for Phase 1. Implemented with pydantic v2 models plus a JSON Schema export. No code exists yet.

## Principles

- One document per Short. It is the only source of truth for UI, AI, preview and render.
- Every element has a stable `id` (ULID string) that never changes when the element moves.
- Time is stored as **integer frames at the project frame rate** plus, for source references, **integer microseconds** in the source file. No floats for positions.
- Every speech clip carries a `source_range` into the original recording. A clip without one is invalid.
- Original media is referenced by path and content hash, never modified.
- Changes happen only through validated **operations** appended to a log. The snapshot is a cache of replayed state.
- `schema_version` is an integer. Each version has a migration function with tests.

## Top level

```json
{
  "schema_version": 1,
  "id": "01J...",
  "meta": {"title": "", "created": "", "modified": "", "language": "de", "revision": 0},
  "video": {"width": 1080, "height": 1920, "fps_num": 30, "fps_den": 1, "codec": "h264"},
  "assets": [],
  "sources": [],
  "transcript": {},
  "story": {},
  "timeline": {"tracks": []},
  "audio": {"music": [], "sfx": [], "speech_enhancement": {}},
  "captions": {},
  "graphics": [],
  "vfx": [],
  "creative_profile_ref": "",
  "edit_plan": {"brief": "", "timed_plan": []},
  "decisions": [],
  "overrides": [],
  "render": {"settings": {}, "history": []},
  "ops_head": "op_id"
}
```

## Key objects

**Asset** `{id, kind, path, sha256, probe, category, product_ref, license, origin}`. `kind` is one of `talking_head, product_photo, packaging, logo, footage, meme, sfx, music, background, generated`. `origin` is `user | library | generated | researched`. Generated visuals must have `origin: generated`.

**Source** `{id, asset_id, duration_us, fps, audio_tracks}`: a recording that story and timeline refer to.

**Transcript** `{source_id, words: [{id, text, start_us, end_us, confidence}], language, engine, ran_on}`.

**Story** `{segments: [{id, source_id, source_range:{start_us,end_us}, word_ids, role, order, reason}]}`. `role` is `hook, context, item, payoff, cta, other`. Reordering changes only `order`. Text is always derived from `word_ids`; it is never typed in by an agent.

**Timeline** `tracks: [{id, kind: video|audio|graphics|caption|vfx, clips: [...]}]`. **Clip** `{id, start_frame, duration_frames, ref: {type, id}, source_range?, params, keyframes, transition_in, transition_out, locked, created_by}`. `created_by` is `user | ai:<agent> | system`.

**Graphic** `{id, component_id, component_version, params, product_refs, start_frame, duration_frames, sound_cue_ids}`.

**Product fact** (separate store, referenced by id) `{product_id, field, value, provenance, source_url?, retrieved_at?, confidence, status}`. `provenance` is one of `spoken | label | researched | ai_inferred`. A graphic that displays a fact must reference a fact with provenance other than `ai_inferred`, or be flagged by QC. Conflicting facts get `status: conflict` and block automatic use.

**Decision** `{id, op_id, agent, model, reason, inputs_hash, cost}`: why an AI operation was made.

**Override** `{id, target_id, field, value, created_by: user}`: a manual choice that AI operations must not replace; an operation that touches an overridden field fails validation unless the user approves.

## Operations

Typed records, appended to `ops.jsonl`: `{op_id, parent_op_id, type, args, inverse, actor, time, reason}`. Each type has an argument schema and an `inverse` that restores the previous state.

Initial set: `create_scene`, `split_clip`, `remove_segment`, `reorder_segment`, `assign_asset`, `add_graphic`, `update_graphic_params`, `add_vfx`, `add_sfx`, `set_music`, `update_caption_style`, `set_transition`, `render_scene`, `set_override`, `revert_to`.

Validation before apply: schema, references exist, ranges inside source, no overlap on a single-clip track, no touching an override, speech rule (every speech clip has a `source_range` within the transcript, text matches words), budget and permission for the actor.

## Versioning, undo, history

Undo and redo walk the operation chain using `inverse`. A **version** is a named pointer to an `op_id`. AI changes arrive as a **proposal**: a set of operations applied to a branch; the user accepts (merge), rejects (discard) or refines. Autosave writes the snapshot and flushes the log. Backups copy the project folder on version tags.

## Open questions

- Whether clip positions should allow sub-frame precision for audio (proposed: audio clips in microseconds, video in frames).
- How to map media-house's `production_project` and edit-plan documents into this model (adapter, Phase 3).
- Where the shared asset library stores cross-project records (app SQLite, proposed).

## Schema v2 (2026-11-28)

`schema_version` 2 adds to the project document: `director_plan` (the plan: scenes, graphics, sounds, effects, transitions), `captions_config` (position, size, colour, words per caption), `music` (track, mood, level, whether a person chose it), `render_settings` (fps, quality, grade, preview tier), `ai_decisions` (task, model, summary, approval) and `Asset.label`. Migration `1 to 2` (`project/store.py`) fills defaults and keeps `captions` in sync. Timeline, tracks, scenes and clips are projections of the plan (`studio/panels.py` draws picture, graphics, captions, sound and music tracks from it); the plan is the single source of truth for the UI, the AI, the preview and the render.

Operations (all with inverses, grouped undo): story operations as before plus `SetCaptions`, `SetMusic`, `SetPlan`, `SplitShot`, `RemoveShot`, `ReorderShot`, `AssignAsset`, `SetShot` (also scene regeneration), `AddGraphic`, `ModifyGraphic` (timing, content, animation parameters), `RemoveGraphic`, `AddSfx`, `AddVfx`, `ChangeTransition`. Manual overrides are derived from the history (operations with actor `user`): an AI actor that touches a shot, the caption settings or the music a person set gets `OverrideLockedError`; undoing the manual operation releases the lock. Version history (`project/versions.py`): numbered snapshots, revert (the state before is kept as a version), backups before overwrites, autosave on change.

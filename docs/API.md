# Developer API and examples

Everything is plain Python 3.13; the CLI and the studio call the same functions.

## One Short from a recording

```python
from pathlib import Path
from pyro_studio.ai.session import make_router
from pyro_studio.assets.library import Library
from pyro_studio.assets.recognise import check_asset
from pyro_studio.director import loop
from pyro_studio.director.pipeline import ProjectResolver, prepare
from pyro_studio.director.resolve import LibraryResolver

raw, proj = Path("raw.mp4"), Path("projects/my_short")
prep = prepare(raw, proj)                      # probe, transcribe (Groq), split story, fetch named products
router = make_router(proj, prep.project.id, budget_usd=3.0)
resolver = LibraryResolver(Library(), ProjectResolver(prep.project),
                           checker=lambda p, q: check_asset(router, p, q))
rounds = loop.improve(prep, raw, proj / "final.mp4", proj / "build", Path("docs/evidence/my_short"),
                      resolver=resolver, router=router, rounds=3)
print(rounds[-1].report.to_dict())             # rhythm metrics of the last round
```

`router=None` uses the rules director only (no model cost).

## The plan and its operations

```python
from pyro_studio.project import operations as ops, plan_ops
from pyro_studio.director.plan import GraphicSpec, Visual

project = ops.apply(project, plan_ops.AssignAsset(shot_id="s03", visual=Visual(kind="logo_card", label="Lidl")), actor="user")
project = ops.apply(project, plan_ops.AddGraphic(shot_id="s03", graphic=GraphicSpec(
    skin="mesc_headline", duration_s=1.2, content={"headline": "LAUT"})), actor="user")
project = ops.undo(project)                    # every operation has an inverse
ops.manual_overrides(project)                  # {"shot:s03"}: AI actors may not change these
```

Plain language: `creative.chat_edit.propose(router, project, "make the cut at 8 s a whip")` then `apply_proposal`. Timestamp plans: `director.edit_plan.parse_plan(project, text, spoken)` and `apply_plan`.

## Graphics

```python
from pyro_studio.graphics import catalogue, overlay, hyperframes
cue = catalogue.to_cue("price_tag", 1.0, overrides={"price": "8,99 €"})
project_dir = overlay.build([cue], Path("out/overlay"), gsap_js=hyperframes.locate().gsap, total_s=4.0)
hyperframes.render(project_dir, Path("out/overlay.webm"), fmt="webm", fps=30)
```

## Effects, sound, music, assets, knowledge

```python
from pyro_studio.render import vfx
from pyro_studio.director.plan import Effect
vfx.apply_effects(clip, [Effect(kind="blur_region", box=(0.3, 0.4, 0.3, 0.1), track=True)], work)

from pyro_studio.audio import music_library, sfx_library
track = music_library.pick(music_library.load(), "hype driving", speech_wpm=170)
bed = music_library.prepare_bed(track, 24.0, Path("bed.wav"))
name, wav = sfx_library.Picker(Path("sfx")).pick("whoosh")     # rotates variants

from pyro_studio.assets.library import Library
Library().search("fireworks night", kinds=("video",))          # FTS5; Library().set_manual(id, tags=[...])

from pyro_studio.knowledge import Knowledge
kb = Knowledge(); kb.add("Gaoo Hammer", "price", "16", "spoken", quote="kostet etwa 16 euro"); kb.conflicts("Gaoo Hammer")
```

## Jobs

```python
from pyro_studio.orchestrator import Job, Orchestrator
report = Orchestrator(Path("work/jobs.json"), max_workers=4).run([
    Job("a", lambda ctx: "A"), Job("b", lambda ctx: ctx.results["a"] + "B", deps=("a",), retries=2)])
```

## Resolve

`resolve_export.export_fcpxml(plan_dump, record, media, out)` writes an FCPXML 1.9 timeline (clips, graphics lane, sound lane, markers); `validate_fcpxml` checks files and durations. Not imported into a running Resolve by this tool.

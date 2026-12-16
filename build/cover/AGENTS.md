# Drawings and maps

This folder is worked with the drawing ontology (`~/.drawing-ontology`). Claude Code and Codex
follow the same instructions here.

- Use the `drawing-core` skill for any drawing, map, sheet or issue in this project.
- Start every session with `drw status`. It prints the stage, the frame, the sources, the views, the
  sheets with their latest drawing, recent moves and open findings. Continue from there.
- State lives in `drawings/register.yaml` (edit it directly, then run `drw check`).
- Source files stay where they are and are never edited here. A wrong source is fixed upstream and
  taken in again.
- Records live in `drawings/records/` and sheets in `drawings/sheets/`. Both are written only by
  `drw intake`, `drw draw` and `drw ingest`; never edit or create them by hand. `drw check` draws
  each current sheet again and reports a record that does not match.
- Images of each sheet are in `drawings/previews/`, made by `drw draw` and `drw look` to be looked
  at. They are not the drawing: never send, issue or commit them, and never make your own.
- The process record lives in `drawings/log.jsonl`. Append only with `drw log`; never edit it by hand.
- Nothing is georeferenced by guess: a file with no CRS needs a declared CRS or a placement with its basis.
- An issue is the person's call: propose decisions as `decided_by: agent-proposed`.

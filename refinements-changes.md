## Refinements & changes log
> Keep this as a running log of scope shifts and design decisions.
> Add newest entries at the top.

### 2026-03-25 — Integrated custom art assets (pygame)
- **Change**: Added sprite loading and theme-safe rendering using the user-provided `GameArtImages` folder.
- **Reason**: Replace placeholder rectangles with the actual cute/cartoony art and enforce “no asset mixing between themes.”
- **Decision**:
  - Implemented an `AssetManager` (cached loads + scaling) for pygame surfaces.
  - Enforced elevator-only character variants by selecting character sprites via the active **theme**.
  - Rendered goals and obstacles with theme-matching sprites; walls are drawn procedurally (no cross-theme wall asset available).
  - Added a small in-game UI bar using provided UI button sprites + a pause overlay.
- **Impact**: Visual readability improved; gameplay rules remain unchanged; levels now display theme-appropriate sprites.
- **AI tools**: Cursor (AI-assisted implementation and refactoring).

---

### 2026-03-25 — Locked core rules + systems spec
- **Change**: Expanded `plan.md` from placeholders into a detailed, authoritative design + implementation plan for **9 to 5**.
- **Reason**: Establish a single source of truth for movement rules, fail/win conditions, input behavior, tile types, level themes, and procedural generation requirements.
- **Decision**:
  - Step-based movement; both characters respond to one input.
  - **Reset only** when either character moves **off-grid** (not on wall collision).
  - Independent blocking per character.
  - Overlap prevention: if next positions collide, **both stay**.
  - Win condition: A reaches Goal A AND B reaches Goal B.
  - Procedural generation approach: **solution-path-first**, then add obstacles, then validate solvable.
- **Impact**: Future code should implement the resolver exactly to match these constraints; docs (`readme.md`, `requirements.txt`) now reflect the game concept and will be updated once the engine/stack is chosen.
- **AI tools**: Cursor (AI-assisted drafting and restructuring).

---

### 2026-03-25 — Switched implementation to Python
- **Change**: Updated docs to target a Python implementation (recommended: `pygame-ce`) and added Python install/run guidance.
- **Reason**: Align the plan and documentation with the intended tech stack.
- **Decision**:
  - Use Python (recommended: 3.12).
  - Use `pygame-ce` for windowing, input handling, and rendering.
- **Impact**: `readme.md` now documents `venv` + `pip install -r requirements.txt`; `requirements.txt` now lists Python dependencies.
- **AI tools**: Cursor (AI-assisted edits).

---

### YYYY-MM-DD — Project initialized
- **Change**: Created baseline project documentation (`plan.md`, `readme.md`, `requirements.txt`, `refinements-changes.md`).
- **Reason**: Establish milestones, tasks, and an audit trail of decisions/scope changes early.
- **Impact**: No functional code yet; documentation-first setup.
- **AI tools**: Cursor (AI-assisted drafting).

---

### Template for new entries
### YYYY-MM-DD — Short title
- **Change**: What changed (scope/features/architecture).
- **Reason**: Why this change was made.
- **Decision**: What option you chose (and key alternatives, if relevant).
- **Impact**: What this affects (APIs, UX, data, timeline).
- **Follow-ups**: Next actions created by this change.
- **AI tools**: What AI tools were used (if any).


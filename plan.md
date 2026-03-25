## Development plan — 9 to 5

### Overview
**9 to 5** is a 2D top-down, grid-based puzzle game where the player controls **two office workers simultaneously using a single input**. The game simulates a full workday by progressing through themed areas. Players must use obstacles and grid manipulation to guide both characters to their respective goals.

### Core mechanics
- **Synchronous dual movement**: both characters respond to one input.
- **Strategic positioning**: blockers/walls can desynchronize movement.
- **Puzzle-solving through obstacle use**: obstacles are the primary “logic gates.”

### Core gameplay rules (authoritative)
#### Movement
- **Both characters respond to one input.**
- **Step-based**: one tile per input.

#### Wall and obstacle rules
- If a character attempts to move into a **wall** or **blocked tile**, that character does **not** move.
- The other character **may still move** if their path is valid.

#### Grid boundary rules (fail condition)
- If **either character moves off-grid**, **both characters fall off and die**, and the level **resets**.
- **Important constraint**: do **not** reset on wall collision; **reset only** on off-grid.

#### Overlap rules
- Characters **cannot occupy the same tile**.
- If a move would cause overlap, **both characters stay in place** for that step.

#### Win condition
- Character **A** reaches **Goal A** AND character **B** reaches **Goal B** (same step not required unless a level explicitly demands it).

### Controls
#### Keyboard
- **W / Up Arrow**: move up
- **S / Down Arrow**: move down
- **A / Left Arrow**: move left
- **D / Right Arrow**: move right

#### Mouse (tile click → one step)
- Click on a tile converts to a directional movement (one step).
- Direction is based on relative position to **Character A**:
  - If horizontal distance > vertical distance:
    - Move right if click is to the right
    - Move left if click is to the left
  - Otherwise:
    - Move down if click is below
    - Move up if click is above
- Mouse input uses the **same movement system** as keyboard.

### Grid system
Represent levels as a 2D array. Grid size can change per level.

#### Tile types
- **EMPTY**
- **WALL**
- **BLOCKER**
- **GOAL_A**
- **GOAL_B**
- **HAZARD**
- **INTERACTIVE**

### Character system
Each character has:
- **id**: `"A"` or `"B"`
- **current position**: `(x, y)`
- **starting position**: `(x, y)`

### Movement system (reference pseudocode)
```text
function moveCharacters(direction):
    nextA = calculateNextPosition(CharacterA.position, direction)
    nextB = calculateNextPosition(CharacterB.position, direction)

    if nextA is off-grid or nextB is off-grid:
        triggerFail()
        return

    if nextA is blocked:
        nextA = CharacterA.position

    if nextB is blocked:
        nextB = CharacterB.position

    if nextA == nextB:
        nextA = CharacterA.position
        nextB = CharacterB.position

    CharacterA.position = nextA
    CharacterB.position = nextB

    move_count += 1
```

### Level system
Each level includes:
- **theme**
- **grid layout**
- **starting positions** for A and B
- **goal positions** for A and B
- **par_moves** (optional efficiency target)

### Themed levels (workday progression)
- **Elevator levels**
  - **Goal**: reach a target floor
  - **Obstacles**: elevator boundaries, walls
  - **Focus**: vertical movement, positioning
- **Office levels**
  - **Goal**: reach desks/workstations
  - **Obstacles**: desks, plants, printers
  - **Focus**: tight navigation
- **Bathroom levels**
  - **Goal**: reach toilets/sinks
  - **Obstacles**: stalls, sinks
  - **Focus**: tight, confined movement
- **Break room levels**
  - **Goal**: reach coffee machine/couch/table
  - **Obstacles**: tables, couches
  - **Focus**: timing and re-synchronization
- **Parking lot levels**
  - **Goal**: reach parking spots
  - **Obstacles**: cars, cones
  - **Focus**: long-path planning

### Dynamic level generation (v1 requirements)
#### Requirements
- Levels must be **solvable**.
- Paths must require **strategic desynchronization** (not just straight lines).
- Levels must allow **both** characters to reach their goals.

#### Generation steps (proposed)
- Create empty grid with desired size.
- Place start positions for Character A and B.
- Place goal positions for A and B.
- Generate a valid solution path by simulating a sequence of moves that brings both characters to their goals.
- Add walls and blockers around the solution path **without blocking it**.
- Validate:
  - No forced overlap
  - No unavoidable off-grid deaths
  - At least one valid solution exists

### Gameplay loop
- Load level
- Player analyzes layout
- Player inputs movement
- Movement system calculates new positions
- If fail condition occurs, reset level
- Repeat until both characters reach their goals
- Score level based on `move_count` and `par_moves`
- Proceed to next level

### Scoring system
- Track `move_count`.
- Optional star rating:
  - **3 stars**: `move_count <= par_moves`
  - **2 stars**: `move_count <= par_moves + 3`
  - **1 star**: level completed

### Visual / UI requirements
- Top-down perspective
- Clear grid and tile distinctions
- Highlight:
  - Characters
  - Goals
  - Obstacles
- Themed visuals per level type

### Critical constraints (do not violate)
- Do **not** reset on wall collision.
- Reset **only** when a character moves off the grid.
- Prevent characters from overlapping.
- Allow one character to be blocked independently of the other.
- Ensure dynamically generated levels are always solvable.

### Milestones (implementation-focused)
#### Milestone 0 — Project setup
- [ ] Choose Python version target (recommended: Python 3.12)
- [ ] Choose Python game library (recommended: `pygame-ce`)
- [ ] Decide target platform(s) (Windows first, then others if needed)
- [ ] Create baseline project structure
- [ ] Add formatting/linting conventions (Python: `ruff` + optional `black`)
- [ ] Establish a minimal “level as 2D array” representation
- [ ] Add an entrypoint script (e.g., `main.py`)

#### Milestone 1 — Core simulation MVP (no fancy art)
- [ ] Grid renderer (debug view is fine)
- [ ] Character data model (A/B) + spawn positions
- [ ] Movement resolver implementing all core rules:
  - [ ] Off-grid fail (resets)
  - [ ] Independent blocking
  - [ ] Overlap prevention (both stay)
  - [ ] Goal detection (A→GoalA, B→GoalB)
- [ ] Keyboard input (WASD + arrows) via pygame event loop
- [ ] Basic reset + level reload (re-initialize level state)

#### Milestone 2 — Levels + UX feedback
- [ ] Static handcrafted levels for each theme (at least 2 per theme)
- [ ] UI feedback:
  - [ ] Move counter
  - [ ] Win/lose state messaging
  - [ ] Goal highlights + character highlights
- [ ] Mouse click-to-step input (relative to Character A) via pygame mouse events

#### Milestone 3 — Scoring + progression
- [ ] `par_moves` per level
- [ ] Star rating logic
- [ ] Level select / progression through “workday”

#### Milestone 4 — Procedural generation v1
- [ ] Solution-path-first generator
- [ ] Validation pass (no forced overlap/off-grid, solvable)
- [ ] Seed support (reproducibility)

#### Milestone 5 — Polish
- [ ] Themed visuals pass
- [ ] Sound/UI polish (optional)
- [ ] Performance sanity check (large grids)

### Task list (living checklist)
#### Next up (recommended order)
- [ ] Create the Python + `pygame-ce` runnable project skeleton
- [ ] Implement the movement resolver exactly per rules above
- [ ] Build 5–10 handcrafted tutorial-ish levels to validate puzzle feel
- [ ] Add mouse click-to-step input
- [ ] Add scoring + par moves
- [ ] Add generator v1 + validation

### AI tools plan (how we’ll maintain these docs)
- Keep `plan.md` as the **source of truth** for rules and implementation order.
- Keep `readme.md` updated with **exact Python run instructions**.
- Keep `requirements.txt` updated as Python dependencies are added.
- Log any scope shifts / rule tweaks / generator design decisions in `refinements-changes.md`.


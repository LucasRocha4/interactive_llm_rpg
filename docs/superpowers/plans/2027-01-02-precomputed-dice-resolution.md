# Precomputed Dice Resolution Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Resolve pending player tests before the on-screen throw, then animate the die into the already-computed face without a corrective post-roll swivel.

**Architecture:** The initial campaign request will compute and store a complete pending resolution server-side without applying it to the campaign. Confirmation consumes that resolution once and returns the final response. The canvas dice engine will steer orientation during the rolling/deceleration phase so the matching face is already presented when motion ends.

**Tech Stack:** Django/Python, existing campaign JSON state and rules engine, JavaScript ES modules, Canvas 2D, Node's built-in test runner.

**Spec:** `docs/superpowers/specs/2027-01-02-precomputed-dice-resolution-design.md`

## Global Constraints

- Keep the complete pending resolution server-side and out of the initial response's visible result fields.
- Do not apply campaign state changes until the player confirms the pending roll.
- A pending roll is resolved once; retries must not rerun randomness, the rules engine, or narration.
- Preserve no-test actions, the no-animation fallback, reduced-motion behavior, and server authority over results.

## Review Focus

- A confirmation retried after success must not apply a stored resolution twice; cover in the pending-roll integration test.
- A pending roll surviving a page reload must retain its precomputed outcome; cover by reloading between pending creation and confirmation.
- Failed or invalid confirmation must not lose or partially apply the pending resolution; cover with the existing stale-ID/invalid-pending cases.
- Multiple tests/reactions in one action must preserve every stored roll and total; cover with the pending-roll integration test.
- Reduced-motion and long/slow throws must still settle on the same target face without a late swivel; cover in the animation unit tests.

---

### Task 1: Persist and consume precomputed campaign resolutions

**Files:**
- Modify: `llm_interactive_rpg/app/views.py`
- Test: `tests/test_turno_campanha.py`

**Interfaces:**
- Consumes: the existing `PedidoMotor`, `ResultadoMotor`, campaign pending-roll identifier, and `_estado_campanha`.
- Produces: a server-only pending resolution that can be consumed by `turno_campanha` on the matching `rolagem_id`.

- [ ] **Step 1: Write a failing pending-resolution integration test**

Update `test_dado_so_rola_na_confirmacao_do_teste_pendente` to assert that the first action request computes the complete test and narration once, returns no visible rolls or state changes, and stores the result across a page reload. Confirming the same ID returns the stored rolls, totals, reactions, and narration without increasing random/narrator call counts; a second confirmation remains `409`.

- [ ] **Step 2: Run the focused test and verify it fails**

Run: `python -m pytest tests/test_turno_campanha.py::TestTurnoCampanha::test_dado_so_rola_na_confirmacao_do_teste_pendente -q`
Expected: FAIL because the initial request currently does not resolve or narrate the test.

- [ ] **Step 3: Implement server-side pending resolution**

In `turno_campanha`, resolve the action once after the engine identifies a player test, retain the calculated response/state in the pending JSON without applying it to ficha/campaign state, and consume it only for the matching confirmation. Preserve the current error behavior for stale IDs and all non-test actions.

- [ ] **Step 4: Run the focused test and the campaign-turn suite**

Run: `python -m pytest tests/test_turno_campanha.py -q`
Expected: PASS, including unchanged no-test and stale-confirmation behavior.

### Task 2: Settle the die on its result during the roll

**Files:**
- Create: `llm_interactive_rpg/frontend/src/lib/diceRolling.js`
- Modify: `llm_interactive_rpg/frontend/src/lib/diceEngine.js`
- Create: `llm_interactive_rpg/frontend/test/diceRolling.test.js`

**Interfaces:**
- Consumes: `orientacaoDaFace`, quaternion helpers from `diceGeometry.js`, and the server result returned by `obterResultado`.
- Produces: a pure orientation-steering helper used by the active rolling loop and testable without a browser canvas.

- [ ] **Step 1: Write failing tests for orientation steering**

Add Node tests proving that steering moves an arbitrary starting orientation toward `orientacaoDaFace(result)` during the rolling interval, reaches that orientation by the stop threshold, and leaves no corrective rotation to perform after settling begins.

- [ ] **Step 2: Run the tests and verify they fail**

Run: `node --test llm_interactive_rpg/frontend/test/diceRolling.test.js`
Expected: FAIL because the current engine only starts `qSlerp` after translational motion has stopped.

- [ ] **Step 3: Implement and integrate continuous orientation steering**

Use the pure helper in `diceEngine.js` while the result is available and the die is still moving. Remove the separate post-stop interpolation; keep the existing settled state, result callback, and reduced-motion behavior.

- [ ] **Step 4: Run the tests and build the frontend**

Run: `node --test llm_interactive_rpg/frontend/test/diceRolling.test.js && npm --prefix llm_interactive_rpg/frontend run build`
Expected: PASS and a successful Vite production build.

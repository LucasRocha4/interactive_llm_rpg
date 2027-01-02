# Precomputed Dice Resolution

## Intent

Reduce the pause between a player's on-screen die throw and seeing the outcome, and make the die visibly settle on the result instead of correcting its orientation after it stops.

## Goals

- When an action needs a player test, calculate and persist its complete resolution, including narration, before asking the player to throw.
- Keep the campaign's visible/persisted gameplay state unchanged until the player confirms the pending roll.
- Resolve a pending roll exactly once; confirmation must consume the stored resolution rather than rerun randomness, the rules engine, or narration.
- Steer the animated die toward the stored result during its roll so it reaches the matching face as it settles.

## Non-goals

- Change which actions require a test or any rules, difficulty, or outcome.
- Generate or choose results in the browser.
- Change actions that do not need a test or remove the no-animation fallback.

## Approaches

- **Pre-roll only:** generate the d20 when the engine identifies a pending test, but keep the existing second request to resolve the action. This is less invasive but can preserve the post-throw wait.
- **Pre-resolve (selected):** calculate the complete action outcome and narration when a test is identified; store it with the pending roll, and apply it only after confirmation. This removes expensive work from the throw/animation path and guarantees one result.

## Constraints and decisions

- Use the existing campaign `estado_jogo` JSON and pending-roll identifier; do not introduce a new service or dependency.
- Keep the pending resolution server-side and out of the initial response's visible result fields.
- Reject stale or duplicate confirmations as today; do not reroll on retry.
- Preserve the current reduced-motion behavior and the existing user-controlled roll interaction.
- Adjust the die's orientation as part of its ongoing deceleration; do not run a separate visible rotation after it has stopped.

## Left to the implementation

- Choose the smallest serialization/reconstruction path compatible with the existing `ResultadoMotor` and campaign response.
- Add focused backend and animation tests using existing project tooling.

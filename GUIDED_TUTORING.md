# Guided tutoring

Lesson help now includes a guided cycle, while existing chat and one-shot help remain available.

```text
Student explains their thinking
    → one focused question/prompt
    → a second, more explicit hint if needed
    → a new-context transfer task
    → feedback and a saved reflection
```

## API

All endpoints require the existing `X-Token` login.

| Method | Endpoint | Input / result |
|---|---|---|
| POST | `/api/tutor/learning/start` | `{question, concept?, work?, item_id?}` → `cycle_id`, diagnosis prompt and memory citation IDs |
| GET | `/api/tutor/learning/{cycle_id}` | Resume the caller's own cycle after refresh |
| POST | `/api/tutor/learning/step` | `{cycle_id, response, stuck?}` → next hint or a newly generated transfer prompt |
| POST | `/api/tutor/learning/transfer` | `{cycle_id, prompt?, answer}` → feedback and `complete` / `needs_practice` |
| POST | `/api/tutor/learning/complete` | `{cycle_id, reflection?}` → mark the reflection step saved |

The cycle is reconstructed from private ELM `tutor_turn` events, so it survives a server restart and a browser refresh. The lesson panel stores only the opaque cycle ID in per-account local storage and fetches the student-scoped state from the API. If a model call fails, the learner's response is already in the event log; the request can be retried at the same phase.

## Evidence limits

- Prompts and responses are scoped to the student and cycle; retrieved memory citation IDs are retained on the cycle and transfer event.
- Hint events record their level. The generated transfer result is stored as one assisted answer observation with an item fingerprint and `item_reviewed=false`.
- A correct transfer result does not immediately declare mastery. Two independent correct answers without hints on different items remain required by the mastery state machine.
- Transfer questions and their grading currently use the configured model, so one generated transfer is a practice signal, not independently audited assessment content. The grader's misconception text is tied to a per-cycle ID and is not promoted to a stable fact from one judgment.
- The panel currently starts with the current lesson/page question or title. It asks the learner to add their reasoning before the first model hint.
- Failure or model outage retains the current cycle and learner text. The older `/api/tutor/help` and AgentScope chat endpoints stay available as one-shot/open-ended help.

## Verification

```powershell
python -m pytest tests/elm/test_guided_tutor.py tests -q -p no:cacheprovider
```

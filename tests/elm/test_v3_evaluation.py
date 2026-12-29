import copy
import json
from pathlib import Path

import pytest
from scripts.eval_education_memory_v3 import validate, window, build_contexts


DATA = Path(__file__).resolve().parents[2] / 'data/evaluation/education_memory_v3/elm_memory_dataset_v3.json'


def test_v3_source_and_early_checkpoint_do_not_expose_future():
    data = json.loads(DATA.read_text('utf-8-sig'))
    assert validate(data)['trajectories'] == len(data['trajectories'])
    t = data['trajectories'][0]
    p = t['checkpoints'][0]
    visible = window(t, p)
    assert visible[-1]['message_id'] == p['history_ends_at_message_id']
    assert len(visible) < sum(len(s['messages']) for s in t['sessions'])
    changed = copy.deepcopy(data)
    changed['trajectories'][0]['checkpoints'][0]['hidden_reference']['relevant_message_ids'].append(
        t['sessions'][-1]['messages'][-1]['message_id'])
    with pytest.raises(AssertionError, match='future reference'):
        validate(changed)


def test_recent_five_is_messages_not_pairs_and_hidden_reference_not_used():
    data = json.loads(DATA.read_text('utf-8-sig'))
    t = data['trajectories'][0]
    p = t['checkpoints'][0]
    visible = window(t, p)
    ctx = build_contexts(visible, p['current_request'], 5, 12, 'summary', {})
    assert ctx['recent_window']['messages'] == visible[-5:]
    assert ctx['summary_recent']['recent_messages'] == visible[-5:]
    exposed = json.dumps(ctx, ensure_ascii=False)
    assert 'hidden_reference' not in exposed and 'memory_targets' not in exposed
    assert {m['message_id'] for m in ctx['bm25_recent']['messages']} <= {m['message_id'] for m in visible}

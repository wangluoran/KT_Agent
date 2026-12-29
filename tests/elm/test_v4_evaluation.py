import copy
import json
from pathlib import Path

import pytest
from scripts.eval_education_memory_v3 import build_contexts, flatten
from scripts.eval_education_memory_v4 import answer_prompt, validate


DATA=Path(__file__).resolve().parents[2]/'data/evaluation/education_memory_v3/elm_memory_dataset_v4_teaching_decision.json'


def test_v4_validates_current_dataset_and_rejects_foreign_evidence():
    data=json.loads(DATA.read_text('utf-8-sig'))
    assert validate(data)['cases']==9
    broken=copy.deepcopy(data)
    broken['cases'][0]['hidden_reference']['evidence_to_consider'].append('D999-M999')
    with pytest.raises(AssertionError,match='Unknown evidence'):
        validate(broken)


def test_v4_answer_prompts_do_not_include_hidden_case_labels():
    data=json.loads(DATA.read_text('utf-8-sig'))
    case=data['cases'][0]
    task=next(s for s in data['decision_sets'] if s['set_id']==case['set_id'])
    visible=flatten(case['history'])
    ctx=build_contexts(visible,task['current_request'],5,12,'',{})['recent_window']
    messages=answer_prompt(task['current_problem'],task['current_request'],ctx)
    user=json.loads(messages[1]['content'])
    assert set(user)=={'current_problem','current_request','available_memory'}
    assert user['available_memory']['messages']==visible[-5:]
    raw=json.dumps(messages,ensure_ascii=False)
    for hidden in ('hidden_reference','variant_label','designed_contrast'):
        assert hidden not in raw


def test_matched_variants_receive_identical_no_memory_input():
    data=json.loads(DATA.read_text('utf-8-sig'))
    sets={s['set_id']:s for s in data['decision_sets']}
    first_three=data['cases'][:3]
    prompts=[answer_prompt(sets[c['set_id']]['current_problem'],sets[c['set_id']]['current_request'],{}) for c in first_three]
    assert prompts[0]==prompts[1]==prompts[2]


def test_bm25_five_hits_and_recent_five_are_deduplicated():
    messages=[{'message_id':f'm{i}', 'role':'student', 'content':f'光学问题编号{i}'} for i in range(12)]
    ctx=build_contexts(messages,'光学问题',5,5,'',{})['bm25_recent']
    assert len(ctx['ranked_retrieval_ids'])==5
    ids=[m['message_id'] for m in ctx['messages']]
    assert len(ids)==len(set(ids))
    assert set(ids)==set(ctx['ranked_retrieval_ids'])|{m['message_id'] for m in messages[-5:]}

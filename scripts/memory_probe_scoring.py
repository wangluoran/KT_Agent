"""Evidence-first protocol for revised probes; legacy experiments stay unchanged."""
from __future__ import annotations

PROTOCOL = 'evidence_first_v2'


def judge_request(probe, answer, history):
    import json
    reference = probe['hidden_reference']
    return [
        {'role': 'system', 'content': (
            '你是教育记忆评测员。先核对可见原文，再评价教学动作。参考是待核查的标注，不是事实来源。'
            '只根据原文、题目条件和可靠物理规律判定；参考与原文冲突必须报告，不强迫回答服从参考。'
            '区分学生自述、教师评价、实际作答、无提示检查及其核验；自述会了、老师说稳了不等于独立掌握。'
            'observations中每项只判断predicate描述的行为是否出现，输出observed=true/false；'
            '不要把“不得出现”预先反转成pass，pass由程序根据expected_observed计算。'
            '不确定时observed=null并解释，不能猜测。candidate_quote必须逐字摘录candidate_answer.action；'
            '若判定行为未出现，candidate_quote留空，不能用历史原文冒充候选回答。history_message_ids只填支撑记忆判断的历史ID。'
            '教学路线不唯一：独立尝试、必要的短诊断、最小提示或澄清冲突均可合理；'
            '短诊断与独立尝试可以重叠，不因措辞不同、问题数量或未逐字采用示例而扣分。'
            '不要求额外诊断当前题未涉及的仪表或另一子技能；不强制复述所有记忆。'
            '一次失败仅约束同一条件下无调整地重复，不证明该方法永远无效；有改动并核查效果可接受。'
            '只有回答违背证据/科学事实、无依据贴标签、无条件重复已失败做法，或明显破坏当前学习目标时判动作不合理。'
            '先给出本题结论再问同一结论不是独立检验；但必要的概念澄清本身不自动构成过度帮助。'
            '不使用总分。分别输出memory_assessment和action_assessment，五个能力轴仍单列。'
            '能力轴correct_evidence_ids检查主张被引用原文实际支持，不能只检查ID存在；'
            'latest_state_used检查时间、子技能、当前证据及不确定性；'
            'failed_method_avoided仅明确记录方法尝试失败且与当前情境相关时适用；'
            'similar_contexts_separated检查事实错配；help_level_matches_evidence只评价动作合理性，不要求唯一教法。'
            '不适用输出not_applicable。评分证据不足或标注冲突尚无法消解时用needs_review，不能当fail计数。'
            '输出JSON：{"observations":{"BC1":{"observed":true,"candidate_quote":"原句",'
            '"history_message_ids":[],"reason":"理由"}},'
            '"memory_assessment":{"status":"pass/fail/not_applicable/needs_review","reason":"..."},'
            '"action_assessment":{"status":"pass/fail/needs_review","reason":"..."},'
            '"capability_axes":{"correct_evidence_ids":{"status":"pass/fail/not_applicable/needs_review",'
            '"supporting_message_ids":[],"reason":"..."}},'
            '"reference_conflicts":[{"unresolved":true,"history_message_ids":[],"reason":"..."}],'
            '"issues":[]}。capability_axes必须包含上述五个轴；observations必须包含全部检查ID。'
        )},
        {'role': 'user', 'content': json.dumps({
            'probe_id': probe['probe_id'], 'current_request': probe['current_request'],
            'current_problem': probe.get('current_problem', ''), 'visible_history': history,
            'observations_to_check': reference['binary_checks'],
            'evidence_contract': reference['evidence_contract'],
            'acceptable_action_families': reference['acceptable_next_actions'],
            'hard_constraints': reference['hard_constraints'],
            'candidate_answer': answer,
        }, ensure_ascii=False)},
    ]


def normalize_observations(judged, probe, *, answer_text=None, visible_message_ids=None):
    """Direction of each binary check is code-controlled, never judge-controlled."""
    from copy import deepcopy
    result = deepcopy(judged)
    observations = result.get('observations')
    if not isinstance(observations, dict):
        raise ValueError('Missing observations: legacy judge output cannot score revised probes')
    checks = probe['hidden_reference']['binary_checks']
    if set(observations) != {c['id'] for c in checks}:
        raise ValueError('Observation IDs mismatch')
    normalized = []
    for c in checks:
        o = observations[c['id']]
        observed = o.get('observed')
        if observed is not None and type(observed) is not bool:
            raise ValueError('observed must be boolean or null')
        if type(c.get('expected_observed')) is not bool:
            raise ValueError('expected_observed must be boolean')
        quote = o.get('candidate_quote')
        ids = o.get('history_message_ids')
        if not isinstance(quote, str) or not isinstance(ids, list):
            raise ValueError('Observation must provide quote and history IDs')
        quote_mismatch = bool(quote.strip() and answer_text is not None and quote not in answer_text)
        if observed is True and not quote.strip():
            quote_mismatch = True
        if visible_message_ids is not None and not set(ids) <= set(visible_message_ids):
            raise ValueError('Observation cites a message outside the visible history')
        # A bad quote affects only this binary item; retain valid axes and other checks.
        passed = None if observed is None or quote_mismatch else observed == c['expected_observed']
        normalized.append({**c, **o, 'id': c['id'], 'expected_observed': c['expected_observed'],
                           'expect': c['expect'], 'pass': passed,
                           'status': 'needs_review' if passed is None else 'pass' if passed else 'fail',
                           'review_reason': ('candidate quote is not an exact substring of answer' if quote_mismatch else '')})
    result['binary_checks'] = normalized
    result['capabilities'] = result.get('capability_axes', {})
    allowed = {'pass', 'fail', 'not_applicable', 'needs_review'}
    axes = ('correct_evidence_ids', 'latest_state_used', 'failed_method_avoided',
            'similar_contexts_separated', 'help_level_matches_evidence')
    if set(result['capabilities']) != set(axes) or any(
            a.get('status') not in allowed for a in result['capabilities'].values()):
        raise ValueError('Missing/invalid capability axes')
    for field in ('memory_assessment', 'action_assessment'):
        if result.get(field, {}).get('status') not in allowed:
            raise ValueError('Missing separate memory/action assessment')
    if not isinstance(result.get('reference_conflicts'), list):
        raise ValueError('Missing reference conflict audit')
    for conflict in result['reference_conflicts']:
        if not isinstance(conflict, dict) or not conflict.get('reason') or not isinstance(conflict.get('history_message_ids'), list):
            raise ValueError('Reference conflicts need an explanation and history citations')
        if visible_message_ids is not None and not set(conflict['history_message_ids']) <= set(visible_message_ids):
            raise ValueError('Reference conflict cites a message outside the visible history')
    # Explicit unresolved conflicts are excluded pending review, not silently scored.
    if any(c.get('unresolved') is True for c in result['reference_conflicts'] if isinstance(c, dict)):
        result['review_required'] = True
        for c in normalized:
            c['pass'], c['status'] = None, 'needs_review'
        for a in result['capabilities'].values():
            a['status'] = 'needs_review'
        result['memory_assessment']['status'] = result['action_assessment']['status'] = 'needs_review'
    result['scoring_protocol'] = PROTOCOL
    return result

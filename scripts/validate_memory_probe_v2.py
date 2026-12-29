"""Validate the evidence-first six-case development probe set without model calls."""
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from scripts.eval_memory_probes import validate

path = root / 'data/evaluation/education_memory_probes_v2/probes.json'
data = json.loads(path.read_text('utf-8'))
result = validate(data)
assert result['probes'] == 6 and result['pairs'] == 3
assert data['scoring_protocol'] == 'evidence_first_v2'
print(json.dumps({'file': str(path), **result,
                  'independent_expert_review': False,
                  'legacy_scores_comparable': False}, ensure_ascii=False))

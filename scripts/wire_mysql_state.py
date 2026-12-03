"""One-time source edit: use the explicit state path adapter in domain stores."""
from pathlib import Path
import re

root=Path(__file__).resolve().parents[1]
modules=['kt/core/auth.py','kt/core/config.py','kt/core/memory.py','kt/core/embedder.py',
 'kt/classroom.py','kt/curriculum.py','kt/lesson_gen.py','kt/runtime.py','kt/lesson_access.py',
 'kt/learning.py','kt/study.py','kt/tutor.py','kt/question_gen.py','kt/knowledge/base.py',
 'kt/knowledge/bank.py','kt/knowledge/graph.py','kt/elm/io_utils.py','kt/elm/store.py',
 'kt/harness/store.py','kt/review/scheduler.py','kt/graph/store.py']
for relative in modules:
    path=root/relative
    text=path.read_text('utf-8')
    text=text.replace('from pathlib import Path','from kt.storage import StatePath as Path')
    if 'from kt.storage import StorageUnavailable' not in text:
        text=text.replace('from kt.storage import StatePath as Path',
                          'from kt.storage import StatePath as Path\nfrom kt.storage import StorageUnavailable')
        text=re.sub(r'(?m)^([ \t]*)except Exception([^\n]*):([^\n]*)$',
            lambda m: m[1]+'except StorageUnavailable:\n'+m[1]+'    raise\n'+m.group(0),text)
    path.write_text(text,'utf-8')
print('State path adapter wired:',len(modules))

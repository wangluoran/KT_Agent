from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from kt.local_services import ensure_services
print(ensure_services())

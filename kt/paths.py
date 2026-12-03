"""kt 包：后端业务代码，按功能分层的单一包。

路径约定统一收敛于此：
  PROJECT_ROOT = 项目根（本包上一级）
  DATA / MODEL_DIR / PUB / SRC_DIR 均相对项目根。

数据边界（全局内容 + 学生私有）：
  全局只读模型资产：DATA 根目录下 question_context/mappings/global_stats/question_features
                    + MODEL_DIR/best.pt
  全局内容库（教师可写、学生只读）：CONTENT_DIR/bank、CONTENT_DIR/kb、CONTENT_DIR/knowledge_graph.json
  学生私有状态：STUDENTS_DIR/<student_id>/{interactions.jsonl, profile.json, tutor_sessions/}
  账号/班级：DATA/users.json、DATA/classes.json、DATA/sessions.json（会话持久化）
"""
from kt.storage import StatePath as Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA = PROJECT_ROOT / "data"          # 全局：模型资产 + 账号 + 内容 + 学生状态
MODEL_DIR = PROJECT_ROOT / "model"    # 训练权重（全局共享）
PUB = PROJECT_ROOT / "public"         # 前端静态资源
SRC_DIR = PROJECT_ROOT / "src"        # 模型训练源码包（dysemkt）
LOG_DIR = PROJECT_ROOT / "logs"       # 运行日志统一目录

CONTENT_DIR = DATA / "content"        # 全局内容库（题库/知识库/图谱）
STUDENTS_DIR = DATA / "students"      # 学生私有状态根


def student_dir(student_id: str) -> Path:
    """返回某学生的私有状态目录（不自动创建；由各模块按需 mkdir）。"""
    safe = "".join(c for c in str(student_id) if c.isalnum() or c in "._-@") or "_anon"
    return STUDENTS_DIR / safe


LOG_DIR.mkdir(parents=True, exist_ok=True)

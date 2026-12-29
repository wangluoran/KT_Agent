# ELM 混合召回接入说明

本次依据 `waterway_digital_human/docs/knowledge_retrieval_enhancement.md` 及 `app/services/agent_service.py` 的实际实现接入：稠密向量与中文稀疏两路召回，再用 RRF 融合名次。参考项目没有额外重排模型，本次也没有声称接入神经重排。

## 实际链路

1. 从当前学生的有效事件账本读取原始学习对话。
2. 在索引前过滤未来事件、已撤回证据、被遗忘会话和当前访问者不可见的数据。
3. 长消息切成最多420字符的片段，相邻窗口重叠60字符，保留事件ID、会话、角色和原文位置。
4. 使用项目现有的 BGE-M3 嵌入配置生成真实向量，在 Qdrant 中建立可重建的派生索引。
5. 当前问题同时发起向量查询和中文 BM25；后者使用中文字符、一至三元组及英文词。
6. 采用 `1/(60+rank)` 等权融合两路名次。向量候选先经过最低余弦分数过滤。
7. 最多保留6个不重叠片段，正文合计不超过2600字符，原文随证据返回，禁止命中一句就展开整场会话。
8. 教学端继续结合已有信念、事实和教学经验，不把向量相似度当成学生掌握概率。

没有明确概念标签时，旧检索器会把不同情节相关性统一置为0.3；本次改为使用实际文本重合程度，并修正两个空课程名称相等也获得图关联加分的问题。

## 配置与启用

使用现有 `ConfigStore` 中的 `emb_base_url`、`emb_model`、运行时嵌入密钥和 Qdrant 配置。未写入新密钥。当前实测嵌入模型为 `BAAI/bge-m3`，1024维。

正常生产 `ELMService()` 在嵌入已配置时自动启用混合召回。显式指定隔离根目录的测试/实验实例需要注入 `hybrid_retriever`，避免测试意外调用外部服务。设置 `ELM_HYBRID_ENABLED=0` 可关闭自动启用。

Qdrant索引按学生、访问者、数据根目录和嵌入模型分隔；事件账本仍是唯一事实来源。Qdrant返回结果必须再次与当前有效片段ID求交，并使用账本正文，不信任旧索引中的正文。已撤回或遗忘的信息不会作为有效结果返回。

向量服务不可用时会降级到稀疏召回，并在 `bundle.retrieval` 中明确返回 `dense_status=failed_sparse_only` 和异常类型，不能把降级结果记为向量检索成功。嵌入缓存按模型和端点分开保存，Qdrant索引可从有效账本重建。

## 实验记录

旧规则版试跑保存在 `reports/elm/education_memory_v3_first5_recent5`，停止后保持原样，不与新版合并计分。

真实向量检索的结构验证在 `reports/elm/education_memory_v3_hybrid_trace`。共11个检查点，检查 `traces/*.json` 中的 `contexts.elm.retrieval`，确认 `dense_status=ok`。

新版模型试跑在 `reports/elm/education_memory_v3_hybrid_recent5`：前5条轨迹、11个检查点、5组。近期窗口均为5条，摘要和BM25基线保持原协议；未改变的请求可复用同端点同模型同提示词缓存。混合ELM的请求与旧版不同，会单独执行。

运行方式：

```powershell
$env:KT_STORAGE_BACKEND='file'
python scripts/eval_education_memory_v3.py --live --hybrid --recent-messages 5 --out reports/elm/education_memory_v3_hybrid_recent5
```

本轮仅使用自然对话，未向任一组提供隐藏错因或正确性标签；因此主要验证情节证据召回与后续回复，不能据此宣称整个教学经验学习过程或真实学习增益已验证。5条数据中包含原dev/test混合，按用户选定的样例做探索性试跑，不称为留出测试。

实际输入包含记忆元数据和近期消息，2600字符上限只限制检索证据正文，不等于整个提示词的token上限。报告单独给出总上下文字符数，不声称已完成统一token成本配平。

## 验证

- 真实BGE-M3嵌入与Qdrant查询；结构验证检查每个点的向量状态。
- 单元测试覆盖无字面重合的向量候选、学生与权限隔离、未来消息、撤回证据、服务失败降级、片段预算以及RRF名次融合。
- 修改后完整 `tests/elm` 共90项通过；模型评分仍需结合完整输出与来源人工核查。

实现入口：`kt/elm/hybrid.py`、`kt/elm/service.py`、`kt/elm/retrieve.py`。本次没有修改参考项目。

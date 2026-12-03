# KT 模型（DySemKT）

- 来源：`region-41.seetacloud.com:48740` `/root/DYsemGKT/outputs/experiments/moocradar_semantic_prefix_s42/`
- 实验：`moocradar_semantic_prefix_s42`，`ablation=none`，`history_scope=prefix`
- 特征：semantic，2510 题 × 1024 维，d_model=128，history=40
- 验证集：accuracy 0.8401，average_precision 0.9567
- SHA256：`79417277c37c8e54e3c77efb791a41b8e0f9a3bf8893c7636ce36e56c022dc97`
- 替换前备份：`backups/model_pre_kt_20261027-111314/`

未采用 XES3G5M（7652×1024）和 DBE-KT2（212×1024），因为题目特征维度与本地题库不一致。

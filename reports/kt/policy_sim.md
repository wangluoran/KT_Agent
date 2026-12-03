# KT 选题策略模拟

> 仅比较选题后的预测分布，不代表学习增益。

| 学生 | 策略 | 选中 p | 在 0.6–0.8 |
|---|---|---|---|
| student_a | random | 0.799 | True |
| student_a | band_0.7 | 0.718 | True |
| student_a | hard_0.45 | 0.497 | False |
| __test_ui_77697 | random | 0.161 | False |
| __test_ui_77697 | band_0.7 | 0.346 | False |
| __test_ui_77697 | hard_0.45 | 0.346 | False |
| student_b | random | 0.211 | False |
| student_b | band_0.7 | 0.607 | True |
| student_b | hard_0.45 | 0.443 | False |

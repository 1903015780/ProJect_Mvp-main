我把它理解成：**gstack 的 `/command` 不是零散 prompt，而是一条按 sprint 组织的“虚拟团队流水线”**。官方 README 直接把流程写成 **Think → Plan → Build → Review → Test → Ship → Reflect**，而且前一步的产出会喂给下一步，所以它更像工位排班表，不像 prompt 大杂烩。([GitHub][1])

### 简要摘要

* **需求与方向**：`/office-hours` 先逼你把问题想清楚，会重构需求、挑战前提、给实现路径；`/plan-ceo-review` 做产品/范围判断；`/autoplan` 则把 CEO → 设计 → 工程 → DX review 串起来一次跑完。([GitHub][1])
* **方案与设计**：`/plan-eng-review` 锁架构、数据流、边界条件和测试；`/plan-design-review` 做“计划阶段”的设计审查；`/plan-devex-review` 看开发者体验；`/design-consultation`、`/design-shotgun`、`/design-html` 分别负责设计系统、出多版视觉方向、把设计落成可用 HTML。([GitHub][1])
* **代码审查与调试**：`/review` 找那些 CI 过了但线上会炸的问题；`/investigate` 强制先查根因再修；`/design-review` 和 `/devex-review` 分别是“上线后”的视觉审查与开发者体验审查。([GitHub][1])
* **测试与安全**：`/qa` 会实际测试并修 bug，`/qa-only` 只出报告；`/cso` 做安全审计；`/benchmark` 跑性能基线。([GitHub][1])
* **浏览器与多 Agent 协作**：`/browse` 给 agent 真实浏览器能力；`/open-gstack-browser` 打开带侧栏的 GStack Browser；`/setup-browser-cookies` 导入真实浏览器 cookies；`/pair-agent` 让别的 AI agent 共享同一个浏览器但各自隔离标签页。([GitHub][1])
* **交付、发布与复盘**：`/ship` 负责同步、测试、推分支、开 PR；`/land-and-deploy` 负责合并、等 CI、部署并验活；`/setup-deploy` 做一次性部署配置；`/canary` 盯发布后健康；`/document-release` 补文档；`/retro` 做回顾。([GitHub][1])
* **辅助工具**：`/codex` 给第二意见；`/careful`、`/freeze`、`/guard`、`/unfreeze` 是防误操作护栏；`/learn` 管理跨会话经验；`/gstack-upgrade` 升级技能包。([GitHub][1])

### 最短理解版本

**最核心的工作流**可以记成：

`/office-hours` → `/autoplan` → 开发 → `/review` → `/qa` → `/ship` → `/land-and-deploy` → `/retro`。([GitHub][1])

### 选命令时的速记

做 **UI/产品体验**：`/plan-design-review` → `/design-review`。
做 **开发者体验**：`/plan-devex-review` → `/devex-review`。
做 **架构/代码质量**：`/plan-eng-review` → `/review`。
懒得分流：直接 `/autoplan`。([GitHub][1])

如果你要，我下一条可以把它再压成一份 **“一眼看懂的 10 行速查表”**。

[1]: https://github.com/garrytan/gstack/blob/main/README.md "gstack/README.md at main · garrytan/gstack · GitHub"

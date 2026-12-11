# Issue 清单（可直接批量建）

> 14 条任务一一对应。用 GitHub CLI 批量建：先 `gh auth login`，然后逐条执行下面的命令。
> 标签约定：`role:A|B|C|D`、`status:未开始`、`due:2026-01-04`。

```powershell
gh issue create --title "A1 跑 H-D4 两臂 × ≥3 seeds" --body "验收标准：台账里出现 6 行 `exp=H-D4` 且 `seeds≥3`\n关联阻塞项：B12 后续\n截止：01-04" --label "role:A" --label "status:未开始"
gh issue create --title "A2 交 Stage-1 基线 ckpt 与训练日志" --body "验收标准：路径与日志可在盘上打开，且写进 `docs/`\n关联阻塞项：B2 / B3\n截止：01-04" --label "role:A" --label "status:未开始"
gh issue create --title "A3 G2 会签 3 条 + 签字" --body "验收标准：`07_交付/签字/01_A_训练推理.md` 签名栏已填\n关联阻塞项：G2\n截止：01-04" --label "role:A" --label "status:未开始"
gh issue create --title "B1 独立复算 H-D3「同库 − 跨库」差" --body "验收标准：你的差值与正文一致；若不一致，先查口径再报分歧\n关联阻塞项：—\n截止：01-04" --label "role:B" --label "status:未开始"
gh issue create --title "B2 核 §5.2 的表述边界" --body "验收标准：正文与答辩材料中无混谈句\n关联阻塞项：—\n截止：01-04" --label "role:B" --label "status:未开始"
gh issue create --title "B3 G2 会签 3 条 + 签字" --body "验收标准：`07_交付/签字/04_B_检索重排.md` 签名栏已填\n关联阻塞项：G2\n截止：01-04" --label "role:B" --label "status:未开始"
gh issue create --title "C1 核 §5 口径表与四条判决文字" --body "验收标准：出勘误清单，或明写「无异议」\n关联阻塞项：—\n截止：01-04" --label "role:C" --label "status:未开始"
gh issue create --title "C2 亲眼看 B13 两张确认图" --body "验收标准：结论写进签字页\n关联阻塞项：B13\n截止：01-04" --label "role:C" --label "status:未开始"
gh issue create --title "C3 引言改口：写清「数据底座」定位" --body "验收标准：修订后的引言段落\n关联阻塞项：B11\n截止：01-04" --label "role:C" --label "status:未开始"
gh issue create --title "C4 G2 会签 3 条 + 签字" --body "验收标准：`07_交付/签字/02_C_评测写作.md` 签名栏已填\n关联阻塞项：G2\n截止：01-04" --label "role:C" --label "status:未开始"
gh issue create --title "D1 在干净检出上跑机械门" --body "验收标准：失败步数 0，并附运行日志\n关联阻塞项：—\n截止：01-04" --label "role:D" --label "status:未开始"
gh issue create --title "D2 核源码包与冻结表对应" --body "验收标准：一一对应，无缺无多\n关联阻塞项：—\n截止：01-04" --label "role:D" --label "status:未开始"
gh issue create --title "D3 投毒 / 鲁棒性实验（若论文写这一节）" --body "验收标准：要么有行，要么有明写的「不做」\n关联阻塞项：—\n截止：01-04" --label "role:D" --label "status:未开始"
gh issue create --title "D4 G2 会签 3 条 + 签字" --body "验收标准：`07_交付/签字/03_D_系统交付.md` 签名栏已填\n关联阻塞项：G2\n截止：01-04" --label "role:D" --label "status:未开始"
```

## 也可以手动建（不想装 gh）

| 编号 | 标题 | 验收标准 |
|---|---|---|
| A1 | 跑 H-D4 两臂 × ≥3 seeds | 台账里出现 6 行 `exp=H-D4` 且 `seeds≥3` |
| A2 | 交 Stage-1 基线 ckpt 与训练日志 | 路径与日志可在盘上打开，且写进 `docs/` |
| A3 | G2 会签 3 条 + 签字 | `07_交付/签字/01_A_训练推理.md` 签名栏已填 |
| B1 | 独立复算 H-D3「同库 − 跨库」差 | 你的差值与正文一致；若不一致，先查口径再报分歧 |
| B2 | 核 §5.2 的表述边界 | 正文与答辩材料中无混谈句 |
| B3 | G2 会签 3 条 + 签字 | `07_交付/签字/04_B_检索重排.md` 签名栏已填 |
| C1 | 核 §5 口径表与四条判决文字 | 出勘误清单，或明写「无异议」 |
| C2 | 亲眼看 B13 两张确认图 | 结论写进签字页 |
| C3 | 引言改口：写清「数据底座」定位 | 修订后的引言段落 |
| C4 | G2 会签 3 条 + 签字 | `07_交付/签字/02_C_评测写作.md` 签名栏已填 |
| D1 | 在干净检出上跑机械门 | 失败步数 0，并附运行日志 |
| D2 | 核源码包与冻结表对应 | 一一对应，无缺无多 |
| D3 | 投毒 / 鲁棒性实验（若论文写这一节） | 要么有行，要么有明写的「不做」 |
| D4 | G2 会签 3 条 + 签字 | `07_交付/签字/03_D_系统交付.md` 签名栏已填 |

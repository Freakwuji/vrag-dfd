# 仪器索引（派生文件，勿手改）

> 生成：`python render_instrument_index.py run`。来源是 `selfcheck.py` 的 `INSTRUMENTS`——
> 也就是 `python selfcheck.py` 真正逐件跑的那张表。**件数以本页行数为准**：
> 手写编号会停在某一轮（`docs/instrument-log.md` 停在 I26 就是这么来的）。

共 **61** 件。每件都必须能回答两个问题：它测什么、它凭什么算「测到了」（负对照）。

| # | 仪器 | 命令 | 测什么 |
|---|---|---|---|
| I01 | `data_tools` | `python data_tools.py selftest` | 清点 / 重叠 / 划分 / 抽检(双盲) / 合并 / 冻版 |
| I02 | `label_audit` | `python label_audit.py --selftest` | raw + Cohen's kappa + bootstrap CI |
| I03 | `leak_check` | `python leak_check.py --selftest` | 帧级 vs 视频级泄漏量 |
| I04 | `contract_lint` | `python contract_lint.py --selftest` | split/fkd/fcot/manifest/results 契约与外键 |
| I05 | `fcot_stats` | `python fcot_stats.py selftest` | 三类占比 / 外键 / Type-3 提到 20% 的对照版 |
| I06 | `retrieval_eval` | `python retrieval_eval.py selftest` | top-1/top-5 / 帧级与视频级 AUC / H-D3 |
| I07 | `ledger_add` | `python ledger_add.py selftest` | 台账写入：无 log/sha/seeds/口径 → 拒写 |
| I08 | `hf_fetch` | `python hf_fetch.py selftest` | hf-mirror 抓取：下载 + 幂等 skip |
| I09 | `build_split_ffpp` | `python build_split_ffpp.py selftest` | FF++ 官方划分：视频级 + 源级双通道泄漏 |
| I10 | `build_split_identity` | `python build_split_identity.py selftest` | 配对集 identity 划分 + source 通道量化 |
| I11 | `frame_vs_video_split` | `python frame_vs_video_split.py selftest` | H-D2：帧级 vs 视频级泄漏量差 |
| I12 | `build_fkd` | `python build_fkd.py selftest` | 索引+像素 → FKD 骨架（真实存在性/1:1/id 唯一/契约兼容） |
| I13 | `build_fcot` | `python build_fcot.py selftest` | FKD → F-CoT 三类（k=5/外键/无同源泄漏/T3≥20%/对付假Type-3） |
| I14 | `make_trace` | `python make_trace.py selftest` | trace.md 生成与校验闭环（哈希稳定/改字节必变/分块读/render↔parse） |
| I15 | `retrieval_features` | `python retrieval_features.py selftest` | 权重无关代理骨干：321 维描述子（HSV/LBP/径向FFT/锐度/通道统计） |
| I16 | `cross_domain_retrieval` | `python cross_domain_retrieval.py selftest` | H-D3 跨域检索退化：同任务换查询域 + 置换零假设 + 同 pair 排除 |
| I17 | `build_celebdf_subset` | `python build_celebdf_subset.py selftest` | DA7 跨库子集：标签映射反转 / 跨标签冲突剔除 / 视频级划分 / 哈希自证 |
| I18 | `paper_numbers` | `python paper_numbers.py selftest` | 论文表格渲染：表号连续 / 每个可追溯数字都在台账 / 渲染幂等 / 无残留占位标记 |
| I19 | `feature_ablation` | `python feature_ablation.py selftest` | 特征族消融（表 3）：维度族首尾相接 / 单族重归一化 / 全族=原向量 / 合成信号定位 |
| I20 | `clip_baseline` | `python clip_baseline.py selftest` | DA6 CLIP 骨干：伪嵌入确定且随路径变 / 单位长 / 负对照与标签无关 / 权重缺失必报错 / dry 产物带禁止引用 |
| I21 | `dim_difficulty` | `python dim_difficulty.py selftest` | H-D1 维度难度：AUC 定义 / 正对照 / 负对照未越零假设 / video 级留一 / 同 seed 可复现 |
| I22 | `fcot_h_d4` | `python fcot_h_d4.py selftest` | H-D4 两臂前提：正/反对照冲突数 / 随机基线贴合 Binomial / 缺证据必计数 / 模板与类型不符必抓到 |
| I23 | `fix_t3_40_arm` | `python fix_t3_40_arm.py` | H-D4 修复臂：只改 prompt_template；样本/标签/证据/类型/冲突剂量逐条断言不变，复测不配对必为 0 |
| I24 | `annotate_fkd` | `python annotate_fkd.py selftest` | DA4 FKD 先验标注：正对照覆盖 / 不变量（label 等偷改必拦）/ 先验冒充 human-verified 必抛 / 未知 method 拒填 |
| I25 | `build_cot_chains` | `python build_cot_chains.py selftest` | DA5 推理链：三类链正对照 / 引用必须逐字接地 / Type-2 错判标签必须相反 / Type-3 干扰 id 必须反侧 / 删自陈句必抛 / 生成确定 |
| I26 | `visual_audit_fkd` | `python visual_audit_fkd.py selftest` | B13 目视抽检聚合：正/负/打乱三对照 / 格式门 / 缺 vision_model 必抛 / 只升级被确认的伪造条目 |
| I27 | `render_g2_signoff` | `python render_g2_signoff.py selftest` | G2 会签页渲染：台账哈希/字节数与盘上实测逐条一致才生成，篡改任一必拒（不让人签一张没核对过的表） |
| I28 | `build_demo_fixture` | `python build_demo_fixture.py selftest` | B8 demo 输入包：引用 id 必须可解析 / Type-3 必须点名干扰项 / 缺先验自陈句拒绝交付 / 图像缺失拒绝 |
| I29 | `build_code_manifest` | `python build_code_manifest.py selftest` | 交付源码包清单：登记表脚本必须在盘上 / 黑户脚本必抛 / 辅助件空用途必抛 / 清单含不包含清单 |
| I30 | `audit_doc_consistency` | `python audit_doc_consistency.py selftest` | 文档一致性：计数声明 vs 盘上事实 / 已完成却写未完成必报 / 历史日志行不参与判定 / 渲染含抓不到什么 |
| I31 | `audit_body_numbers` | `python audit_body_numbers.py selftest` | 正文数字溯源：paper/main.md 每个小数必须落到台账 value（平写/百分写/计数）或可现算派生量（Wilson 端点、百分点差、sd 倍数及其差）/ 编造小数必红 / 正负号不混用 |
| I32 | `audit_delivery_numbers` | `python audit_delivery_numbers.py selftest` | 交付件数字核对：整本 pdf 小数集合与正文双向相等 / 单章 pdf 每个小数按七类判定溯源 / 抽取为空不算通过 / 缺一个必红 |
| I33 | `audit_asset_fkd` | `python audit_asset_fkd.py selftest` | 盘上资产实测：IndexFlatIP 直接解析（余量必须 0）/ 单位归一化 / 标签均衡 / 建库集与测试集路径级与源级零重叠 / 两库 real 侧路径差异如实报出 |
| I34 | `exp_real_backbone_retrieval` | `python exp_real_backbone_retrieval.py selftest` | 真骨干 × 真库四格：Effort/CLIP 查询 × 两个库，同源与非同源都报；读数是盘上真权重与真库算出来的，标签打乱负对照必须回到 0.5 |
| I35 | `build_fkd_manifest` | `python build_fkd_manifest.py selftest` | FKD 交接清单：条目/标签/源/注解/路径风格/索引哈希全部从盘上现算，幂等 + 与盘上清单逐字段比对 + 翻一比特哈希必变 + 与测试集重叠必须为 0 |
| I36 | `check_handoff_ready` | `python check_handoff_ready.py selftest` | 交接就绪：P3 侧按 manifest 解析库（条目/元数据/单位向量/提取器字节与哈希）、A 侧冻结件 sha16 与台账逐条一致且供料单参数名在源码里真有；负对照三连：改坏条目数/dim/塞假参数都必须报出来 |
| I37 | `build_b13_batches` | `python build_b13_batches.py selftest` | B13 拆批：60 张拆成 3×20（同种子同顺序），每批独立 kit_hash + local→global 映射；负对照：换图后 hash 必变、页面无本机绝对路径、batch_map 覆盖 1..60 不重不漏 |
| I38 | `build_defense_qa` | `python build_defense_qa.py selftest` | 答辩问答：每问含口答/依据/别踩三段，数字全部由台账与审计器注入；反向对照：手打小数必须被拒、取不存在的 variant 必须抛 |
| I39 | `render_instrument_index` | `python render_instrument_index.py selftest` | 仪器索引派生：从 INSTRUMENTS 渲染 docs/instrument-index.md，件数=行数；反向对照：凭空加一件必须点名缺它 |
| I40 | `check_b13_kits` | `python check_b13_kits.py selftest` | B13 复核包能不能真拿去做：三批 20 图/20 行/kit_hash 内嵌/导出名/localStorage，三包并集=batch_map 60 行；负对照四类改坏必须报 |
| I41 | `check_open_items` | `python check_open_items.py selftest` | 复核处置表不留空：B1..B13 齐 / 状态标准或带括注 / 有人认领 / 卡点命令的脚本真在盘 / 已处置的证据文件可核；四类改坏必须报 |
| I42 | `build_signoff_sheet` | `python build_signoff_sheet.py selftest` | G2 会签一页清单：四份分页 12 条确认项 + 冻结件数 + 已签 N/4（问既有仪器，不自己数）；缺页/少条必须拒出 |
| I43 | `freeze_artifact` | `python freeze_artifact.py selftest` | 冻版工具：sha/bytes 由盘上实测；同路径不同 sha 必须 --replace；越界路径与空 note 拒写 |
| I44 | `build_defense_script` | `python build_defense_script.py selftest` | 答辩口播稿：稿内每个 >=10 整数与小数必须在现算集合里；手插 999/0.0123 必须拒出稿 |
| I45 | `check_limits_claims` | `python check_limits_claims.py selftest` | §六 局限段 12 条声称 vs 盘上：覆盖率/接地率/图数/库规模/交集；改坏数值、删段、模式漂移都必须响 |
| I46 | `audit_selftest_traps` | `python audit_selftest_traps.py selftest` | 扫全部自检里的假绿：自证断言（raise 消息带断言关键词）与空负对照；命中即红 |
| I47 | `build_hd4_supply` | `python build_hd4_supply.py selftest` | H-D4 供料单现算：0.2/0.4 臂按实测 Type-3 占比+整臂带链选文件；全空链的臂拒绝出单 |
| I48 | `audit_chain_claims` | `python audit_chain_claims.py selftest` | 文档说的链/标注状态 vs 盘上：R1 带链说成空、R2 空说成带链、R3 只点一个臂、R4/R5 头 8 行状态过期 |
| I49 | `audit_defense_materials` | `python audit_defense_materials.py selftest` | 答辩四物料的数字溯源：复用口播稿 untraced，剥标识符/章节号/千分位后判野数字 |
| I50 | `trace_number` | `python trace_number.py selftest` | 数字溯源查询：数 → 台账行+日志 exit=0+正文出处；未命中给最近候选（答辩现场用） |
| I51 | `check_package_runnable` | `python check_package_runnable.py selftest` | 源码包可跑性：解压到空目录跑 compileall + 冒烟脚本；负对照塞一个语法错必须被抓 |
| I52 | `build_role_tasks` | `python build_role_tasks.py selftest` | 给其他角色的任务清单：md+docx 同一数据源；「还差多少」全部现算，签字状态复用 render_g2_signoff |
| I53 | `build_progress_card` | `python build_progress_card.py selftest` | 每日进度卡：一行字贴群，六个字段全部现算；改实测值卡片必须跟着变 |
| I54 | `close_round` | `python close_round.py selftest` | 收尾顺序一键化：make_trace 必须比重打口播稿先跑（口播稿引用 trace 行数）；顺序判据有负对照 |
| I55 | `build_status_views` | `python build_status_views.py selftest` | 三张表生成器：从四份 roles/*/STATUS.md + 台账现算 TASKS/STATUS/BLOCKERS/ISSUES；非法状态与缺角色都抛 |
| I56 | `build_report_docx` | `python build_report_docx.py selftest` | 报告数据侧章节 docx：数字只能按 variant 从台账取 / 正文每个小数反核台账 / 手打数字必拒 / 缺失 variant 必拒 |
| I57 | `build_deck_data_pages` | `python build_deck_data_pages.py selftest` | 答辩数据侧页：与报告共用同一套取值口径 / 小数反核台账 / 无检验禁写显著 / 排版溢出体检 |
| I58 | `audit_p15_citation` | `python audit_p15_citation.py selftest` | p15 引用门：原论文报告值被引用时同处必须标「未复现」/ 清单与人脸文档同源 / 数字边界防误命中 |
| I59 | `build_report_full_docx` | `python build_report_full_docx.py selftest` | 整本报告渲染：markdown 唯一正文源 / 转换不改数（小数集合双向比对）/ 表图编号连续且被正文引用 / 空集不许算通过 |
| I60 | `build_code_package` | `python build_code_package.py selftest` | 源码打包：清单承诺的必须都在 / 逐字节回开自证 / 台账引用的日志随包发布 / 镜像仓库布局 |
| I61 | `audit_doc_commands` | `python audit_doc_commands.py selftest` | 文档命令可执行性审计：文档里写的每条命令必须能被解析（脚本存在 + 参数名在源码里），只读白名单命令再真跑一遍；白名单外绝不执行，避免审计改写被审计的文件 |

## 怎么用这一页

1. **想知道某句话能不能说**：找到对应的仪器，跑它的 `selftest`；只跑 `run` 不够——
   `run` 只说「这次测到多少」，`selftest` 才回答「它测不到时会说什么」。
2. **想加一件新仪器**：写进 `selfcheck.py` 的 `INSTRUMENTS` 再跑 `run`，本页自动跟上；
   手改本页会在下一轮被覆盖。
3. **冷启动**（别人拿到源码包）会跳过依赖资产的几件，跳过项在 `selfcheck.py` 的 `COLD_SKIP` 里，
   且会明写「本次没判 N 项」——测不到不写成通过。

## 这一页抓不到什么

- 它只证明「这些仪器被登记过」，不证明每件的判据都够狠；判据强度只能靠各件的 `selftest` 负对照。
- 仪器件数不等于覆盖维度：44 件里有一半是同一类病（口径、溯源、冷跑）的不同外衣。


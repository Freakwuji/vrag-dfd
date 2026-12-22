# 源码交付包：清单与复验入口

> 由 `python build_code_manifest.py` 生成。**本包不复制脚本**：复制品会和原件漂移，演示的是副本、台账记的是原件，比没有包更危险。脚本唯一真源在 `05_代码与实验/data/`。

## 一键复验（任何人，三条命令）

```powershell
cd 05_代码与实验/data
$env:PYTHONIOENCODING="utf-8"
python selfcheck.py                # 仪器自检（61 件，退出码 = 失败仪器数）
python run_gate.py --strict        # 机械门：FAIL=0 WARN=0 且失败步数 0
python render_g2_signoff.py verify # 冻结产物哈希 vs 盘上
```

## 环境（本机实测，不保证别机）

- Python 3.12.10｜torch 2.12.0+cpu（无 GPU 也能全量跑完数据侧，全部测量是 CPU 级）
- transformers 5.27.0（CLIP 骨干用）；**不依赖** huggingface_hub / datasets / open_clip / timm
- 官方源不可达时走 `hf_fetch.py`（hf-mirror 续传，幂等 skip）
- 数据集不在包内：图像根目录见 `07_交付/demo_fixture/*/input.json` 的绝对路径字段

## 清单：data/ 下 90 个脚本，全部有身份

规则：要么进仪器登记表（有 selftest、能被打红），要么在 `code_helpers.json` 写清用途。**黑户脚本会让构建直接失败**——这条规则专治『写了个脚本用完忘登记，半年后没人知道它是干什么的』。

| 类别 | 脚本 | sha256_16 | 怎么跑 | 干什么 |
|---|---|---|---|---|
| 仪器 | `annotate_fkd.py` | `ae4a4132a07897eb` | `selftest` | DA4 FKD 先验标注：正对照覆盖 / 不变量（label 等偷改必拦）/ 先验冒充 human-verified 必抛 / 未知 method 拒填 |
| 仪器 | `audit_asset_fkd.py` | `989b9b20938cd352` | `selftest` | 盘上资产实测：IndexFlatIP 直接解析（余量必须 0）/ 单位归一化 / 标签均衡 / 建库集与测试集路径级与源级零重叠 / 两库 real 侧路径差异如实报出 |
| 仪器 | `audit_body_numbers.py` | `a574680061542455` | `selftest` | 正文数字溯源：paper/main.md 每个小数必须落到台账 value（平写/百分写/计数）或可现算派生量（Wilson 端点、百分点差、sd 倍数及其差）/ 编造小数必红 / 正负号不混用 |
| 仪器 | `audit_chain_claims.py` | `4981955cd3e390aa` | `selftest` | 文档说的链/标注状态 vs 盘上：R1 带链说成空、R2 空说成带链、R3 只点一个臂、R4/R5 头 8 行状态过期 |
| 仪器 | `audit_defense_materials.py` | `b1a721e592a1a1dc` | `selftest` | 答辩四物料的数字溯源：复用口播稿 untraced，剥标识符/章节号/千分位后判野数字 |
| 仪器 | `audit_delivery_numbers.py` | `4a666c4a090d56a8` | `selftest` | 交付件数字核对：整本 pdf 小数集合与正文双向相等 / 单章 pdf 每个小数按七类判定溯源 / 抽取为空不算通过 / 缺一个必红 |
| 仪器 | `audit_doc_commands.py` | `8fb9fcd409735f44` | `selftest` | 文档命令可执行性审计：文档里写的每条命令必须能被解析（脚本存在 + 参数名在源码里），只读白名单命令再真跑一遍；白名单外绝不执行，避免审计改写被审计的文件 |
| 仪器 | `audit_doc_consistency.py` | `155d6b3936bc71b8` | `selftest` | 文档一致性：计数声明 vs 盘上事实 / 已完成却写未完成必报 / 历史日志行不参与判定 / 渲染含抓不到什么 |
| 仪器 | `audit_p15_citation.py` | `1be3be1a49a6619d` | `selftest` | p15 引用门：原论文报告值被引用时同处必须标「未复现」/ 清单与人脸文档同源 / 数字边界防误命中 |
| 仪器 | `audit_selftest_traps.py` | `453ea5c4d5986b34` | `selftest` | 扫全部自检里的假绿：自证断言（raise 消息带断言关键词）与空负对照；命中即红 |
| 仪器 | `build_b13_batches.py` | `2d8dbe7aeb268b69` | `selftest` | B13 拆批：60 张拆成 3×20（同种子同顺序），每批独立 kit_hash + local→global 映射；负对照：换图后 hash 必变、页面无本机绝对路径、batch_map 覆盖 1..60 不重不漏 |
| 仪器 | `build_celebdf_subset.py` | `1a246468e69ee799` | `selftest` | DA7 跨库子集：标签映射反转 / 跨标签冲突剔除 / 视频级划分 / 哈希自证 |
| 仪器 | `build_code_manifest.py` | `6ef8bf48e8c6c9d8` | `selftest` | 交付源码包清单：登记表脚本必须在盘上 / 黑户脚本必抛 / 辅助件空用途必抛 / 清单含不包含清单 |
| 仪器 | `build_code_package.py` | `bade1d5cd4ba0ee1` | `selftest` | 源码打包：清单承诺的必须都在 / 逐字节回开自证 / 台账引用的日志随包发布 / 镜像仓库布局 |
| 仪器 | `build_cot_chains.py` | `8ba1e45f1613c2ac` | `selftest` | DA5 推理链：三类链正对照 / 引用必须逐字接地 / Type-2 错判标签必须相反 / Type-3 干扰 id 必须反侧 / 删自陈句必抛 / 生成确定 |
| 仪器 | `build_deck_data_pages.py` | `a3a65e94d916e4e4` | `selftest` | 答辩数据侧页：与报告共用同一套取值口径 / 小数反核台账 / 无检验禁写显著 / 排版溢出体检 |
| 仪器 | `build_defense_qa.py` | `8d0b7357d7c2318b` | `selftest` | 答辩问答：每问含口答/依据/别踩三段，数字全部由台账与审计器注入；反向对照：手打小数必须被拒、取不存在的 variant 必须抛 |
| 仪器 | `build_defense_script.py` | `1a12d881c276e4cb` | `selftest` | 答辩口播稿：稿内每个 >=10 整数与小数必须在现算集合里；手插 999/0.0123 必须拒出稿 |
| 仪器 | `build_demo_fixture.py` | `374081cb8422c577` | `selftest` | B8 demo 输入包：引用 id 必须可解析 / Type-3 必须点名干扰项 / 缺先验自陈句拒绝交付 / 图像缺失拒绝 |
| 仪器 | `build_fcot.py` | `b66135518f604a33` | `selftest` | FKD → F-CoT 三类（k=5/外键/无同源泄漏/T3≥20%/对付假Type-3） |
| 仪器 | `build_fkd.py` | `785a1a0ca168c927` | `selftest` | 索引+像素 → FKD 骨架（真实存在性/1:1/id 唯一/契约兼容） |
| 仪器 | `build_fkd_manifest.py` | `e1801144e0a7c748` | `selftest` | FKD 交接清单：条目/标签/源/注解/路径风格/索引哈希全部从盘上现算，幂等 + 与盘上清单逐字段比对 + 翻一比特哈希必变 + 与测试集重叠必须为 0 |
| 仪器 | `build_hd4_supply.py` | `cb6b408010a76d5f` | `selftest` | H-D4 供料单现算：0.2/0.4 臂按实测 Type-3 占比+整臂带链选文件；全空链的臂拒绝出单 |
| 仪器 | `build_progress_card.py` | `f1f23264c47e7a34` | `selftest` | 每日进度卡：一行字贴群，六个字段全部现算；改实测值卡片必须跟着变 |
| 仪器 | `build_report_docx.py` | `a137b30c8ba2d0c3` | `selftest` | 报告数据侧章节 docx：数字只能按 variant 从台账取 / 正文每个小数反核台账 / 手打数字必拒 / 缺失 variant 必拒 |
| 仪器 | `build_report_full_docx.py` | `2de7b0ef5678ca30` | `selftest` | 整本报告渲染：markdown 唯一正文源 / 转换不改数（小数集合双向比对）/ 表图编号连续且被正文引用 / 空集不许算通过 |
| 仪器 | `build_role_tasks.py` | `96e038a98aa10ff5` | `selftest` | 给其他角色的任务清单：md+docx 同一数据源；「还差多少」全部现算，签字状态复用 render_g2_signoff |
| 仪器 | `build_signoff_sheet.py` | `f2b3cbd77b67a790` | `selftest` | G2 会签一页清单：四份分页 12 条确认项 + 冻结件数 + 已签 N/4（问既有仪器，不自己数）；缺页/少条必须拒出 |
| 仪器 | `build_split_ffpp.py` | `65e28ad14bfee4e0` | `selftest` | FF++ 官方划分：视频级 + 源级双通道泄漏 |
| 仪器 | `build_split_identity.py` | `bfc146b801488ad3` | `selftest` | 配对集 identity 划分 + source 通道量化 |
| 仪器 | `build_status_views.py` | `3e1706d3dd7c3f5d` | `selftest` | 三张表生成器：从四份 roles/*/STATUS.md + 台账现算 TASKS/STATUS/BLOCKERS/ISSUES；非法状态与缺角色都抛 |
| 仪器 | `check_b13_kits.py` | `699be41a1ae9c2ce` | `selftest` | B13 复核包能不能真拿去做：三批 20 图/20 行/kit_hash 内嵌/导出名/localStorage，三包并集=batch_map 60 行；负对照四类改坏必须报 |
| 仪器 | `check_handoff_ready.py` | `1873a436fe834d06` | `selftest` | 交接就绪：P3 侧按 manifest 解析库（条目/元数据/单位向量/提取器字节与哈希）、A 侧冻结件 sha16 与台账逐条一致且供料单参数名在源码里真有；负对照三连：改坏条目数/dim/塞假参数都必须报出来 |
| 仪器 | `check_limits_claims.py` | `162532415e5efa6e` | `selftest` | §六 局限段 12 条声称 vs 盘上：覆盖率/接地率/图数/库规模/交集；改坏数值、删段、模式漂移都必须响 |
| 仪器 | `check_open_items.py` | `96fe560974057c99` | `selftest` | 复核处置表不留空：B1..B13 齐 / 状态标准或带括注 / 有人认领 / 卡点命令的脚本真在盘 / 已处置的证据文件可核；四类改坏必须报 |
| 仪器 | `check_package_runnable.py` | `5499bcafdc7dedf5` | `selftest` | 源码包可跑性：解压到空目录跑 compileall + 冒烟脚本；负对照塞一个语法错必须被抓 |
| 仪器 | `clip_baseline.py` | `c7a1171553878038` | `selftest` | DA6 CLIP 骨干：伪嵌入确定且随路径变 / 单位长 / 负对照与标签无关 / 权重缺失必报错 / dry 产物带禁止引用 |
| 仪器 | `close_round.py` | `7007deee3a2f0d03` | `selftest` | 收尾顺序一键化：make_trace 必须比重打口播稿先跑（口播稿引用 trace 行数）；顺序判据有负对照 |
| 仪器 | `contract_lint.py` | `6e2c3ad2dca0a899` | `--selftest` | split/fkd/fcot/manifest/results 契约与外键 |
| 仪器 | `cross_domain_retrieval.py` | `2f0daa51a48042ad` | `selftest` | H-D3 跨域检索退化：同任务换查询域 + 置换零假设 + 同 pair 排除 |
| 仪器 | `data_tools.py` | `f49931be2a41b1b7` | `selftest` | 清点 / 重叠 / 划分 / 抽检(双盲) / 合并 / 冻版 |
| 仪器 | `dim_difficulty.py` | `413dadccdc8dd68b` | `selftest` | H-D1 维度难度：AUC 定义 / 正对照 / 负对照未越零假设 / video 级留一 / 同 seed 可复现 |
| 仪器 | `exp_real_backbone_retrieval.py` | `8294a3d254207f34` | `selftest` | 真骨干 × 真库四格：Effort/CLIP 查询 × 两个库，同源与非同源都报；读数是盘上真权重与真库算出来的，标签打乱负对照必须回到 0.5 |
| 仪器 | `fcot_h_d4.py` | `b7377fdefb30f51a` | `selftest` | H-D4 两臂前提：正/反对照冲突数 / 随机基线贴合 Binomial / 缺证据必计数 / 模板与类型不符必抓到 |
| 仪器 | `fcot_stats.py` | `c6f1199fcba5cce2` | `selftest` | 三类占比 / 外键 / Type-3 提到 20% 的对照版 |
| 仪器 | `feature_ablation.py` | `05cf7f39f270b219` | `selftest` | 特征族消融（表 3）：维度族首尾相接 / 单族重归一化 / 全族=原向量 / 合成信号定位 |
| 仪器 | `fix_t3_40_arm.py` | `378a7e1928b4b096` | `` | H-D4 修复臂：只改 prompt_template；样本/标签/证据/类型/冲突剂量逐条断言不变，复测不配对必为 0 |
| 仪器 | `frame_vs_video_split.py` | `2c8042b7562698c9` | `selftest` | H-D2：帧级 vs 视频级泄漏量差 |
| 仪器 | `freeze_artifact.py` | `06ad5d645163970d` | `selftest` | 冻版工具：sha/bytes 由盘上实测；同路径不同 sha 必须 --replace；越界路径与空 note 拒写 |
| 仪器 | `hf_fetch.py` | `a3a73910ec46ad11` | `selftest` | hf-mirror 抓取：下载 + 幂等 skip |
| 仪器 | `label_audit.py` | `870bbe74c1dab1f3` | `--selftest` | raw + Cohen's kappa + bootstrap CI |
| 仪器 | `leak_check.py` | `81ace30fccc04e58` | `--selftest` | 帧级 vs 视频级泄漏量 |
| 仪器 | `ledger_add.py` | `ac14087fb800a0b9` | `selftest` | 台账写入：无 log/sha/seeds/口径 → 拒写 |
| 仪器 | `make_trace.py` | `3ea4efff1b4c23dc` | `selftest` | trace.md 生成与校验闭环（哈希稳定/改字节必变/分块读/render↔parse） |
| 仪器 | `paper_numbers.py` | `1f0eea277e00bf27` | `selftest` | 论文表格渲染：表号连续 / 每个可追溯数字都在台账 / 渲染幂等 / 无残留占位标记 |
| 仪器 | `render_g2_signoff.py` | `17cef1c8cf361cad` | `selftest` | G2 会签页渲染：台账哈希/字节数与盘上实测逐条一致才生成，篡改任一必拒（不让人签一张没核对过的表） |
| 仪器 | `render_instrument_index.py` | `ddd01f92574a001d` | `selftest` | 仪器索引派生：从 INSTRUMENTS 渲染 docs/instrument-index.md，件数=行数；反向对照：凭空加一件必须点名缺它 |
| 仪器 | `retrieval_eval.py` | `2f7abf67add86f83` | `selftest` | top-1/top-5 / 帧级与视频级 AUC / H-D3 |
| 仪器 | `retrieval_features.py` | `988ad04410776f34` | `selftest` | 权重无关代理骨干：321 维描述子（HSV/LBP/径向FFT/锐度/通道统计） |
| 仪器 | `trace_number.py` | `5ce2411eef158fcb` | `selftest` | 数字溯源查询：数 → 台账行+日志 exit=0+正文出处；未命中给最近候选（答辩现场用） |
| 仪器 | `visual_audit_fkd.py` | `e958d076de2cf65e` | `selftest` | B13 目视抽检聚合：正/负/打乱三对照 / 格式门 / 缺 vision_model 必抛 / 只升级被确认的伪造条目 |
| 辅助 | `audit_deck_numbers.py` | `c268a600a836a3ac` | `（辅助件，无 selftest）` | 答辩页数字溯源审计：抽取 07_交付/答辩_数据侧.pptx 的全部数字 token，逐个回查台账 value/n 或写明理由的口径常量；未命中即非零退出（selftest 里塞入假数宁可它红） |
| 辅助 | `audit_docx_mirror.py` | `635405c24b84903f` | `（辅助件，无 selftest）` | docx↔markdown 结构镜像审计：md 的每个标题/表头/图都要在 报告_全本.docx 里点名找到，缺一即非零退出；报告是 60% 的分，转换器静默吞一节时现有门禁全绿 |
| 辅助 | `audit_stats.py` | `4253fc9189e8d18b` | `（辅助件，无 selftest）` | 统计口径审计：分母、n 与 n−1、单/双侧一致性复查 |
| 辅助 | `b13_branch.py` | `4fd0c95f214233e4` | `（辅助件，无 selftest）` | B13 结账器：按 11:50 预注册阈值机械判「通道有效 / 该样本量下目视证据不足」，给 Wilson 区间、与 12 张试点的 Fisher 单侧 p、该抄哪段预写结论；判分支不许人眼看表 |
| 辅助 | `build_b13_kit.py` | `5a874ec97e30e179` | `（辅助件，无 selftest）` | B13 盲判包出页器：60 张固定种子打散后生成页面 + key.csv + 复核指南，并断言顺序不泄漏标签（runs≥20、最长同标签段≤8、fake/real 各 30）；原按源数据顺序摆，前 30 假后 30 真 |
| 辅助 | `build_evidence_index.py` | `5935b7c0b317e88b` | `（辅助件，无 selftest）` | 证据定位索引：从 F-CoT 链生成 results/evidence_index.json（sample_id → evidence_id/prompt_hash/evidence_ids/kb_version），并核验每条引用在 FKD 里真实存在（悬空引用计数可证伪） |
| 辅助 | `build_gaps.py` | `83807719350b7b71` | `（辅助件，无 selftest）` | 文献缺口表渲染：『清单里没有 X』必须真的是没有（现算计数） |
| 辅助 | `build_literature.py` | `424c884d7041950b` | `（辅助件，无 selftest）` | 文献库构建与 id 解析率现算（Crossref 主 + arXiv 补） |
| 辅助 | `fetch_resume.py` | `c671d940c8ed62fd` | `（辅助件，无 selftest）` | 断点续传下载器（官方源不通时的分片续传，幂等 skip） |
| 辅助 | `fig_h_d3.py` | `de6c05de535d17cf` | `（辅助件，无 selftest）` | 图 1 渲染：柱高/零假设上界全部从 feats JSON 现读，不手标 |
| 辅助 | `freeze_ledger.py` | `1d51965dde856915` | `（辅助件，无 selftest）` | 冻结清单写入台账 frozen（项目根相对路径 + 现算 sha256_16） |
| 辅助 | `h_d2_leak_auc.py` | `21ee657e296fe627` | `（辅助件，无 selftest）` | H-D2 效应侧：帧级 vs 视频级划分下的 AUC 差（机制之外的量） |
| 辅助 | `ingest_b13_judgments.py` | `bd348525f877e399` | `（辅助件，无 selftest）` | B13 复核包回收端：把复核人发回的 csv 并成六个可入账的数（已判/看不出/人工判对率/伪造检出/真图误报/错例分布）；拒绝少于 60 行、取值非法、编号重复或越界，不许部分判定冒充整体 |
| 辅助 | `log_and_ledger.py` | `c095906ee15e8788` | `（辅助件，无 selftest）` | 第一批入账：把日志里的数字连同 log 指针与 code_sha 写进台账 |
| 辅助 | `log_and_ledger_batch2.py` | `b082901516abcc02` | `（辅助件，无 selftest）` | 第二批入账（与第一批分开：前 7 行已入账且校验通过，不重复覆盖） |
| 辅助 | `log_and_ledger_batch3.py` | `41f02f427f5ae589` | `（辅助件，无 selftest）` | 第三批入账（单列一批：新增臂与指标口径不同，混批会掩盖差异） |
| 辅助 | `log_and_ledger_batch4.py` | `28aefee2fc2dfce3` | `（辅助件，无 selftest）` | 第四批入账（表 2 四臂 × 四个量：top-1/top-5/零假设均值/上界） |
| 辅助 | `log_and_ledger_batch5.py` | `450bbd6e7abce55f` | `（辅助件，无 selftest）` | 第五批入账（后续轮次的补录行） |
| 辅助 | `paths.py` | `c8dee1e7160a66f8` | `（辅助件，无 selftest）` | 仓库内路径由 __file__ 推、仓库外大件（数据集/模型）走环境变量 VRAG_DATASETS/VRAG_MODELS 并给可读报错；用于消除 13 个脚本里写死的本机绝对路径，保证别人 clone 后能跑 |
| 辅助 | `redeliver.py` | `0a81041116e37f9e` | `（辅助件，无 selftest）` | 一条命令重出全部交付物并过门：步骤顺序即依赖（trace 早于打包、门在最后），并校验 pdf 不比 docx 旧（docx→pdf 只能走宿主 office_convert） |
| 辅助 | `render_handoff.py` | `02f091d5b30d1e97` | `（辅助件，无 selftest）` | 接管卡渲染：映射盘上文件 + 现算哈希 + 台账是否 frozen + 当前状态 |
| 辅助 | `render_hd4_doc.py` | `7081261c02675ba4` | `（辅助件，无 selftest）` | H-D4 说明文档渲染（数字取自 JSON，不手填） |
| 辅助 | `render_ledger_snapshot.py` | `e67c1ef1f3156dce` | `（辅助件，无 selftest）` | 台账快照与角色交接骨架渲染器：run=全量入账表（报告逐行对数字）；handoff=按 A/B/C/D 四角色分组的供料骨架（A 用品是供料单指针，B/C/D 各一节）（数字全部来自台账 + 必带口径 + 还缺什么） |
| 辅助 | `render_proto_freeze.py` | `f0c27bb670b3e798` | `（辅助件，无 selftest）` | G2 签字页底稿：签字页上的哈希必须从磁盘现算 |
| 辅助 | `render_review_disposition.py` | `553a8b7d8e0471c4` | `（辅助件，无 selftest）` | 复核处置表渲染：把 docs/review.md 的 B1–B13 逐条换成「现在的证据（现算）+ 状态（已处置/部分/需他人）+ 谁 + 哪句命令」，不改 review.md 原文（发现归发现、处置归处置） |
| 辅助 | `run_gate.py` | `7e8f3e5db79fbccc` | `（辅助件，无 selftest）` | 本地机械门包装：把 WARN 升级为 FAIL，并加台账日志闸门 / 表格一致性 / trace 自证三步 |
| 辅助 | `sample_visual_audit.py` | `15e6dcf2c41b7a00` | `（辅助件，无 selftest）` | B13 目视抽检的分层抽样器（固定种子 + 按 source_video 轮转 + 预声明截断规则） |
| 辅助 | `selfcheck.py` | `4e744b91b6f54fbf` | `（辅助件，无 selftest）` | 仪器自检运行器本身（登记表的宿主；它自己不在表里，由 run_gate 的退出码守） |
| 辅助 | `watch_deliveries.py` | `2907311c00095e41` | `（辅助件，无 selftest）` | 只读到件探针：看 ②③④⑤ 四件（B13 判定 csv / 会签填写 / H-D4 的 A 侧行 / B、D 两节文件）到了没有，到了就打印下一步命令；无到件退出码 0，有到件 2。读数须与阻塞清单同口径 |

## 台账与追溯

- 台账：`05_代码与实验/data/results/results.json`（每行带 log 指针、code_sha、seeds、口径）
- 追溯表：`docs/trace.md`（全量文件 sha256_16，`python make_trace.py --verify` 可自证）
- 台账快照（供报告核对）：`07_交付/台账快照.md`

## 本包**不**包含的东西（避免误会）

- 训练与推理代码：角色 A；demo 界面与模型接线：角色 D（数据侧只交 `demo_fixture/` 输入资产与判据）
- Effort 骨干权重、CLIP-LoRA 权重：本机网络下不可得，相关结论已在论文局限写明
- 视觉复核通道：`visual_audit_fkd.py` 只裁决答案，不生成答案；重跑需要人工/模型重新回答


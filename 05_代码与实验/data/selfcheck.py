# -*- coding: utf-8 -*-
"""数据侧仪器自检（DA1.4）：一条命令跑完全部仪器的 selftest。

对应 paper-pipeline「仪器登记」：测量工具本身必须先被验证，测出来的数才算数。
退出码 = 失败仪器数（0 = 全绿）。改完任何数据脚本后必须跑这个。
"""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

INSTRUMENTS = [
    ("data_tools",     ["data_tools.py", "selftest"],           "清点 / 重叠 / 划分 / 抽检(双盲) / 合并 / 冻版"),
    ("label_audit",    ["label_audit.py", "--selftest"],        "raw + Cohen's kappa + bootstrap CI"),
    ("leak_check",     ["leak_check.py", "--selftest"],         "帧级 vs 视频级泄漏量"),
    ("contract_lint",  ["contract_lint.py", "--selftest"],      "split/fkd/fcot/manifest/results 契约与外键"),
    ("fcot_stats",     ["fcot_stats.py", "selftest"],           "三类占比 / 外键 / Type-3 提到 20% 的对照版"),
    ("retrieval_eval", ["retrieval_eval.py", "selftest"],       "top-1/top-5 / 帧级与视频级 AUC / H-D3"),
    ("ledger_add",     ["ledger_add.py", "selftest"],           "台账写入：无 log/sha/seeds/口径 → 拒写"),
    ("hf_fetch",       ["hf_fetch.py", "selftest"],             "hf-mirror 抓取：下载 + 幂等 skip"),
    ("build_split_ffpp", ["build_split_ffpp.py", "selftest"],   "FF++ 官方划分：视频级 + 源级双通道泄漏"),
    ("build_split_identity", ["build_split_identity.py", "selftest"], "配对集 identity 划分 + source 通道量化"),
    ("frame_vs_video_split", ["frame_vs_video_split.py", "selftest"], "H-D2：帧级 vs 视频级泄漏量差"),
    ("build_fkd",      ["build_fkd.py", "selftest"],             "索引+像素 → FKD 骨架（真实存在性/1:1/id 唯一/契约兼容）"),
    ("build_fcot",     ["build_fcot.py", "selftest"],            "FKD → F-CoT 三类（k=5/外键/无同源泄漏/T3≥20%/对付假Type-3）"),
    ("make_trace",     ["make_trace.py", "selftest"],            "trace.md 生成与校验闭环（哈希稳定/改字节必变/分块读/render↔parse）"),
    ("retrieval_features", ["retrieval_features.py", "selftest"], "权重无关代理骨干：321 维描述子（HSV/LBP/径向FFT/锐度/通道统计）"),
    ("cross_domain_retrieval", ["cross_domain_retrieval.py", "selftest"], "H-D3 跨域检索退化：同任务换查询域 + 置换零假设 + 同 pair 排除"),
    ("build_celebdf_subset", ["build_celebdf_subset.py", "selftest"], "DA7 跨库子集：标签映射反转 / 跨标签冲突剔除 / 视频级划分 / 哈希自证"),
("paper_numbers", ["paper_numbers.py", "selftest"], "论文表格渲染：表号连续 / 每个可追溯数字都在台账 / 渲染幂等 / 无残留占位标记"),
("feature_ablation", ["feature_ablation.py", "selftest"], "特征族消融（表 3）：维度族首尾相接 / 单族重归一化 / 全族=原向量 / 合成信号定位"),
("clip_baseline", ["clip_baseline.py", "selftest"], "DA6 CLIP 骨干：伪嵌入确定且随路径变 / 单位长 / 负对照与标签无关 / 权重缺失必报错 / dry 产物带禁止引用"),
("dim_difficulty", ["dim_difficulty.py", "selftest"], "H-D1 维度难度：AUC 定义 / 正对照 / 负对照未越零假设 / video 级留一 / 同 seed 可复现"),
("fcot_h_d4", ["fcot_h_d4.py", "selftest"], "H-D4 两臂前提：正/反对照冲突数 / 随机基线贴合 Binomial / 缺证据必计数 / 模板与类型不符必抓到"),
("fix_t3_40_arm", ["fix_t3_40_arm.py"], "H-D4 修复臂：只改 prompt_template；样本/标签/证据/类型/冲突剂量逐条断言不变，复测不配对必为 0"),
("annotate_fkd", ["annotate_fkd.py", "selftest"], "DA4 FKD 先验标注：正对照覆盖 / 不变量（label 等偷改必拦）/ 先验冒充 human-verified 必抛 / 未知 method 拒填"),
("build_cot_chains", ["build_cot_chains.py", "selftest"], "DA5 推理链：三类链正对照 / 引用必须逐字接地 / Type-2 错判标签必须相反 / Type-3 干扰 id 必须反侧 / 删自陈句必抛 / 生成确定"),
("visual_audit_fkd", ["visual_audit_fkd.py", "selftest"], "B13 目视抽检聚合：正/负/打乱三对照 / 格式门 / 缺 vision_model 必抛 / 只升级被确认的伪造条目"),
("render_g2_signoff", ["render_g2_signoff.py", "selftest"], "G2 会签页渲染：台账哈希/字节数与盘上实测逐条一致才生成，篡改任一必拒（不让人签一张没核对过的表）"),
("build_demo_fixture", ["build_demo_fixture.py", "selftest"], "B8 demo 输入包：引用 id 必须可解析 / Type-3 必须点名干扰项 / 缺先验自陈句拒绝交付 / 图像缺失拒绝"),
("build_code_manifest", ["build_code_manifest.py", "selftest"], "交付源码包清单：登记表脚本必须在盘上 / 黑户脚本必抛 / 辅助件空用途必抛 / 清单含不包含清单"),
("audit_doc_consistency", ["audit_doc_consistency.py", "selftest"], "文档一致性：计数声明 vs 盘上事实 / 已完成却写未完成必报 / 历史日志行不参与判定 / 渲染含抓不到什么"),
("audit_body_numbers", ["audit_body_numbers.py", "selftest"], "正文数字溯源：paper/main.md 每个小数必须落到台账 value（平写/百分写/计数）或可现算派生量（Wilson 端点、百分点差、sd 倍数及其差）/ 编造小数必红 / 正负号不混用"),
("audit_delivery_numbers", ["audit_delivery_numbers.py", "selftest"], "交付件数字核对：整本 pdf 小数集合与正文双向相等 / 单章 pdf 每个小数按七类判定溯源 / 抽取为空不算通过 / 缺一个必红"),
("audit_asset_fkd", ["audit_asset_fkd.py", "selftest"], "盘上资产实测：IndexFlatIP 直接解析（余量必须 0）/ 单位归一化 / 标签均衡 / 建库集与测试集路径级与源级零重叠 / 两库 real 侧路径差异如实报出"),
("exp_real_backbone_retrieval", ["exp_real_backbone_retrieval.py", "selftest"], "真骨干 × 真库四格：Effort/CLIP 查询 × 两个库，同源与非同源都报；读数是盘上真权重与真库算出来的，标签打乱负对照必须回到 0.5"),
("build_fkd_manifest", ["build_fkd_manifest.py", "selftest"], "FKD 交接清单：条目/标签/源/注解/路径风格/索引哈希全部从盘上现算，幂等 + 与盘上清单逐字段比对 + 翻一比特哈希必变 + 与测试集重叠必须为 0"),
("check_handoff_ready", ["check_handoff_ready.py", "selftest"], "交接就绪：P3 侧按 manifest 解析库（条目/元数据/单位向量/提取器字节与哈希）、A 侧冻结件 sha16 与台账逐条一致且供料单参数名在源码里真有；负对照三连：改坏条目数/dim/塞假参数都必须报出来"),
("build_b13_batches", ["build_b13_batches.py", "selftest"], "B13 拆批：60 张拆成 3×20（同种子同顺序），每批独立 kit_hash + local→global 映射；负对照：换图后 hash 必变、页面无本机绝对路径、batch_map 覆盖 1..60 不重不漏"),
("build_defense_qa", ["build_defense_qa.py", "selftest"], "答辩问答：每问含口答/依据/别踩三段，数字全部由台账与审计器注入；反向对照：手打小数必须被拒、取不存在的 variant 必须抛"),
("render_instrument_index", ["render_instrument_index.py", "selftest"], "仪器索引派生：从 INSTRUMENTS 渲染 docs/instrument-index.md，件数=行数；反向对照：凭空加一件必须点名缺它"),
("check_b13_kits", ["check_b13_kits.py", "selftest"], "B13 复核包能不能真拿去做：三批 20 图/20 行/kit_hash 内嵌/导出名/localStorage，三包并集=batch_map 60 行；负对照四类改坏必须报"),
("check_open_items", ["check_open_items.py", "selftest"], "复核处置表不留空：B1..B13 齐 / 状态标准或带括注 / 有人认领 / 卡点命令的脚本真在盘 / 已处置的证据文件可核；四类改坏必须报"),
("build_signoff_sheet", ["build_signoff_sheet.py", "selftest"], "G2 会签一页清单：四份分页 12 条确认项 + 冻结件数 + 已签 N/4（问既有仪器，不自己数）；缺页/少条必须拒出"),
("freeze_artifact", ["freeze_artifact.py", "selftest"], "冻版工具：sha/bytes 由盘上实测；同路径不同 sha 必须 --replace；越界路径与空 note 拒写"),
("build_defense_script", ["build_defense_script.py", "selftest"], "答辩口播稿：稿内每个 >=10 整数与小数必须在现算集合里；手插 999/0.0123 必须拒出稿"),
("check_limits_claims", ["check_limits_claims.py", "selftest"], "§六 局限段 12 条声称 vs 盘上：覆盖率/接地率/图数/库规模/交集；改坏数值、删段、模式漂移都必须响"),
("audit_selftest_traps", ["audit_selftest_traps.py", "selftest"], "扫全部自检里的假绿：自证断言（raise 消息带断言关键词）与空负对照；命中即红"),
("build_hd4_supply", ["build_hd4_supply.py", "selftest"], "H-D4 供料单现算：0.2/0.4 臂按实测 Type-3 占比+整臂带链选文件；全空链的臂拒绝出单"),
("audit_chain_claims", ["audit_chain_claims.py", "selftest"], "文档说的链/标注状态 vs 盘上：R1 带链说成空、R2 空说成带链、R3 只点一个臂、R4/R5 头 8 行状态过期"),
("audit_defense_materials", ["audit_defense_materials.py", "selftest"], "答辩四物料的数字溯源：复用口播稿 untraced，剥标识符/章节号/千分位后判野数字"),
("trace_number", ["trace_number.py", "selftest"], "数字溯源查询：数 → 台账行+日志 exit=0+正文出处；未命中给最近候选（答辩现场用）"),
("check_package_runnable", ["check_package_runnable.py", "selftest"], "源码包可跑性：解压到空目录跑 compileall + 冒烟脚本；负对照塞一个语法错必须被抓"),
("build_role_tasks", ["build_role_tasks.py", "selftest"], "给其他角色的任务清单：md+docx 同一数据源；「还差多少」全部现算，签字状态复用 render_g2_signoff"),
("build_progress_card", ["build_progress_card.py", "selftest"], "每日进度卡：一行字贴群，六个字段全部现算；改实测值卡片必须跟着变"),
("close_round", ["close_round.py", "selftest"], "收尾顺序一键化：make_trace 必须比重打口播稿先跑（口播稿引用 trace 行数）；顺序判据有负对照"),
("build_status_views", ["build_status_views.py", "selftest"], "三张表生成器：从四份 roles/*/STATUS.md + 台账现算 TASKS/STATUS/BLOCKERS/ISSUES；非法状态与缺角色都抛"),
("build_report_docx", ["build_report_docx.py", "selftest"], "报告数据侧章节 docx：数字只能按 variant 从台账取 / 正文每个小数反核台账 / 手打数字必拒 / 缺失 variant 必拒"),
("build_deck_data_pages", ["build_deck_data_pages.py", "selftest"], "答辩数据侧页：与报告共用同一套取值口径 / 小数反核台账 / 无检验禁写显著 / 排版溢出体检"),
("audit_p15_citation", ["audit_p15_citation.py", "selftest"], "p15 引用门：原论文报告值被引用时同处必须标「未复现」/ 清单与人脸文档同源 / 数字边界防误命中"),
("build_report_full_docx", ["build_report_full_docx.py", "selftest"], "整本报告渲染：markdown 唯一正文源 / 转换不改数（小数集合双向比对）/ 表图编号连续且被正文引用 / 空集不许算通过"),
("build_code_package", ["build_code_package.py", "selftest"], "源码打包：清单承诺的必须都在 / 逐字节回开自证 / 台账引用的日志随包发布 / 镜像仓库布局"),
    ("audit_doc_commands", ["audit_doc_commands.py", "selftest"],
     "文档命令可执行性审计：文档里写的每条命令必须能被解析（脚本存在 + 参数名在源码里），只读白名单命令再真跑一遍；白名单外绝不执行，避免审计改写被审计的文件"),
]

# data_tools 没有 --selftest，用 fixture 跑一遍最小链路代替
FIXTURE_CONFIG = os.path.join(os.environ.get("TEMP", "."), "dt_fixture", "config.json")


# 只在冷目录（DSH_COLD=1）跳过的仪器：它们的输入是 07_交付 的产物，不是代码。
COLD_SKIP = {
    "audit_delivery_numbers": "审的是 07_交付/*.pdf（冷目录里没有交付件，缺件报红是正确行为）",
    "audit_docx_mirror": "审的是 07_交付/报告_全本.docx（同上）",
}


def run(name, args, desc, quiet=True):
    cmd = [PY, os.path.join(HERE, args[0])] + args[1:]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0
    tag = "PASS" if ok else "FAIL"
    print("[%s] %-14s %s" % (tag, name, desc))
    if not ok:
        tail = (r.stdout or "") + (r.stderr or "")
        for line in tail.strip().splitlines()[-6:]:
            print("       | " + line)
    elif not quiet:
        for line in (r.stdout or "").strip().splitlines():
            print("       | " + line)
    return 0 if ok else 1


def main():
    print("== 数据侧仪器自检 ==")
    fails = 0
    cold = os.environ.get("DSH_COLD") == "1"
    skipped = []
    for name, args, desc in INSTRUMENTS:
        if cold and name in COLD_SKIP:
            skipped.append(name)
            print("[SKIP] %-14s %s" % (name, COLD_SKIP[name]))
            continue
        fails += run(name, args, desc)

    if skipped:
        print("   冷跑跳过 %d 台（输入是交付件，不是代码）：%s"
              % (len(skipped), "、".join(skipped)))
    print("—— 失败仪器数 = %d ——" % fails)
    if fails:
        print("改完规则/脚本必须全绿才算数（paper-pipeline 硬约束：仪器未校准，测量不算数）")
    return fails


if __name__ == "__main__":
    sys.exit(main())

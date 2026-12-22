# 数据底座全貌对账（trace.md）

> 生成：`python 05_代码与实验/data/make_trace.py`，共 **322** 个文件。
> 生成时间：2026-12-22 21:53:11+0800 ｜ 校验：`python make_trace.py --verify`（不一致即非 0 退出）

**这份文件是检查点，不是说明文档。** 拿到它 + 仓库，任何人都能判断
「某个数字背后的文件有没有被改过」。改任何一个登记文件而不同步本表 → `--verify` 报错。

`sha256_16` = 文件全部字节 sha256 的前 16 位。原始数据像素**不在本表**
（那是数据集不是我的产物），只登记清单/索引/统计，见 §H。

## 0 分区汇总

| 区 | 文件数 | 总大小 | 为什么算证据 |
|---|---|---|---|
| A 划分产物 | 7 | 22.6 KB | train/val/test 冻结体，A/C 直接消费；哈希已内嵌可自证 |
| B 取证知识库 FKD | 5 | 1402.4 KB | Stage-2 检索的知识库条目（800 条 1:1 骨架） |
| C 指令数据 F-CoT | 5 | 6474.1 KB | 三类指令数据两臂（T3=20% 主臂 / 40% 对照臂） |
| D 清单与索引 | 3 | 1326.7 KB | 样本清单 + 索引（外键的源头，不含像素） |
| I 检索特征与 H-D3 | 15 | 62842.8 KB | 代理骨干特征矩阵与 H-D3 测量结果（不是 CLIP/Effort） |
| E 台账 | 1 | 206.6 KB | 每个进论文的数字的落账文件（I7 闸门写入） |
| F 运行日志 | 182 | 278.3 KB | 台账每行的 log 指向这里；日志头部带 exit= 标记 |
| G 仪器代码 | 90 | 960.9 KB | 仪器 + 编排/渲染脚本；台账的 code_sha 由这批文件算出 |
| J 文献与缺口（G1） | 5 | 70.8 KB | 课程 95 条 + 清单外补充 8 篇的可解析 id，以及由之生成的缺口分析 |
| H 数据来源清单 | 9 | 172.0 KB | 第三方镜像的 provenance（原始像素不入本表，见 docs/data-availability.md） |

## A 划分产物

| 文件 | sha256_16 | 大小(B) | mtime |
|---|---|---|---|
| `05_代码与实验/data/splits/h_d2_leak.json` | `45fd3ecf380c9515` | 1472 | 2026-12-09 20:47 |
| `05_代码与实验/data/splits/split_v1_celebdf.json` | `d8055437c75233dd` | 1323 | 2026-12-09 21:54 |
| `05_代码与实验/data/splits/split_v1_ffpp.json` | `782e9d1bde339f9d` | 8914 | 2026-12-09 21:15 |
| `05_代码与实验/data/splits/split_v1_frame_level.json` | `eca8ad9d63022dc9` | 590 | 2026-12-09 21:15 |
| `05_代码与实验/data/splits/split_v1_identity.json` | `28ba5ca36f179273` | 2583 | 2026-12-09 21:15 |
| `05_代码与实验/data/splits/split_v1_sowaiba.json` | `7cd28d7b61b7b90b` | 7700 | 2026-12-09 21:15 |
| `05_代码与实验/data/splits/split_v1_video_level.json` | `278443fb3d2bdf29` | 604 | 2026-12-09 21:15 |

## B 取证知识库 FKD

| 文件 | sha256_16 | 大小(B) | mtime |
|---|---|---|---|
| `05_代码与实验/data/fkd/fkd_v1_fake_half.jsonl` | `76c7de7771bee5a3` | 311784 | 2026-12-09 20:58 |
| `05_代码与实验/data/fkd/fkd_v1_sowaiba_400pairs.jsonl` | `61f04ccc9f6c7f7a` | 182000 | 2026-12-09 21:12 |
| `05_代码与实验/data/fkd/fkd_v1_sowaiba_400pairs_annotated.jsonl` | `b8c2175e07f10b70` | 469600 | 2026-12-10 02:34 |
| `05_代码与实验/data/fkd/fkd_v1_sowaiba_400pairs_annotated_v2.jsonl` | `7d7b0a547326115a` | 469620 | 2026-12-10 03:37 |
| `05_代码与实验/data/fkd/visual_audit_raw_12.jsonl` | `5f99e9cbc78355f7` | 3021 | 2026-12-10 03:33 |

## C 指令数据 F-CoT

| 文件 | sha256_16 | 大小(B) | mtime |
|---|---|---|---|
| `05_代码与实验/data/fcot/fcot_v1.jsonl` | `89af97655fc74a14` | 443360 | 2026-12-09 21:26 |
| `05_代码与实验/data/fcot/fcot_v1_cot.jsonl` | `5fd2e11c44ce69be` | 2582104 | 2026-12-11 10:08 |
| `05_代码与实验/data/fcot/fcot_v1_t3_40.jsonl` | `2ae1b1a9f58fb801` | 478080 | 2026-12-09 21:26 |
| `05_代码与实验/data/fcot/fcot_v1_t3_40_fix.jsonl` | `051b195c56000bc6` | 480796 | 2026-12-22 21:52 |
| `05_代码与实验/data/fcot/fcot_v1_t3_40_fix_cot.jsonl` | `d0df43180865580d` | 2645097 | 2026-12-11 10:08 |

## D 清单与索引

| 文件 | sha256_16 | 大小(B) | mtime |
|---|---|---|---|
| `05_代码与实验/data/splits/celebdf_subset_v1.csv` | `d33f9cc83369b65a` | 1169261 | 2026-12-09 21:54 |
| `05_代码与实验/data/splits/manifest_sowaiba.jsonl` | `c5e54bb4ac801000` | 150560 | 2026-12-09 21:14 |
| `05_代码与实验/data/splits/manifest_v1.jsonl` | `3925ce5bdfc4ccda` | 38734 | 2026-12-09 20:41 |

## I 检索特征与 H-D3

| 文件 | sha256_16 | 大小(B) | mtime |
|---|---|---|---|
| `05_代码与实验/data/feats/_b_recheck_clip.json` | `3beb55b875090304` | 2435 | 2026-12-11 18:57 |
| `05_代码与实验/data/feats/_dry_plumbing.json` | `f4487ea61b5214ec` | 3317265 | 2026-12-10 00:20 |
| `05_代码与实验/data/feats/_h_d3_dry.json` | `11027ea96f16f2a4` | 2450 | 2026-12-10 00:21 |
| `05_代码与实验/data/feats/clip_v1.json` | `e26a95306ac9bd76` | 19745435 | 2026-12-10 01:40 |
| `05_代码与实验/data/feats/h_d1_dims.json` | `2b5f89a052cbe440` | 1259 | 2026-12-10 00:39 |
| `05_代码与实验/data/feats/h_d3_ablation.json` | `769d62ddfdace49b` | 14629 | 2026-12-11 18:52 |
| `05_代码与实验/data/feats/h_d3_clip.json` | `3beb55b875090304` | 2435 | 2026-12-10 01:40 |
| `05_代码与实验/data/feats/h_d3_proxy_rerun.json` | `1c31cb94dcd6044f` | 2446 | 2026-12-10 01:35 |
| `05_代码与实验/data/feats/h_d3_proxy_v1.json` | `a6e3f30360df8b0c` | 1308 | 2026-12-09 21:43 |
| `05_代码与实验/data/feats/h_d3_proxy_v2.json` | `fdf7ad18464f2339` | 2415 | 2026-12-09 21:54 |
| `05_代码与实验/data/feats/h_d4_ratio.json` | `9826c486e6bcbdab` | 2972 | 2026-12-10 02:08 |
| `05_代码与实验/data/feats/proxy_celebdf_full.json` | `9c5c61840b1cbef6` | 26743145 | 2026-12-09 22:55 |
| `05_代码与实验/data/feats/proxy_v1.json` | `16e633d6804c5aa2` | 4903385 | 2026-12-09 21:40 |
| `05_代码与实验/data/feats/proxy_v2.json` | `ac3dd64f18f573c0` | 9475203 | 2026-12-09 21:54 |
| `05_代码与实验/data/results/fig_h_d3.png` | `c71b8dff2c85220b` | 134252 | 2026-12-10 00:07 |

## E 台账

| 文件 | sha256_16 | 大小(B) | mtime |
|---|---|---|---|
| `05_代码与实验/data/results/results.json` | `db2974d97e93edbc` | 211515 | 2026-12-22 21:30 |

## F 运行日志

| 文件 | sha256_16 | 大小(B) | mtime |
|---|---|---|---|
| `_agent/runs/2026-12-09-数据侧测量/01_h_d2.log` | `bd62da36306472bf` | 1887 | 2026-12-09 21:31 |
| `_agent/runs/2026-12-09-数据侧测量/02_fkd.log` | `2c16a92ee2b803cb` | 528 | 2026-12-09 21:31 |
| `_agent/runs/2026-12-09-数据侧测量/03_fcot_main.log` | `4cebe40e83844e3b` | 541 | 2026-12-09 21:31 |
| `_agent/runs/2026-12-09-数据侧测量/04_fcot_t3_40.log` | `d6c75e5b565b2e56` | 547 | 2026-12-09 21:31 |
| `_agent/runs/2026-12-09-数据侧测量/05_identity_split.log` | `e54a7c1fc0d02faa` | 204 | 2026-12-09 21:31 |
| `_agent/runs/2026-12-09-数据侧测量/06_ffpp_split.log` | `eaedcd99e973313f` | 201 | 2026-12-09 21:31 |
| `_agent/runs/2026-12-09-数据侧测量/07_selfcheck.log` | `961818ae987bb4a1` | 1068 | 2026-12-09 21:31 |
| `_agent/runs/2026-12-09-数据侧测量/code_sha.txt` | `553924054690768f` | 558 | 2026-12-09 21:31 |
| `_agent/runs/2026-12-09-数据侧测量/logs.json` | `83f81cdc144f8ee1` | 765 | 2026-12-09 21:31 |
| `_agent/runs/2026-12-09-特征族消融/01_ablation.log` | `efc4171c82c66822` | 1922 | 2026-12-10 00:24 |
| `_agent/runs/2026-12-09-特征族消融/02_selftest.log` | `54b8b9893b7ffabb` | 475 | 2026-12-09 23:53 |
| `_agent/runs/2026-12-09-论文对账/01_audit_stats.log` | `1ded64f6632bc1a5` | 748 | 2026-12-09 22:08 |
| `_agent/runs/2026-12-09-论文对账/02_paper_numbers.log` | `4bdc3fa277d395c9` | 2839 | 2026-12-09 22:08 |
| `_agent/runs/2026-12-09-论文对账/03_audit_stats_v2.log` | `b3a84208875d3671` | 748 | 2026-12-09 22:23 |
| `_agent/runs/2026-12-09-论文对账/04_paper_numbers_selftest.log` | `52ecdb069b6cc4f5` | 351 | 2026-12-09 22:23 |
| `_agent/runs/2026-12-09-论文对账/code_sha.txt` | `aa723c6ad5ca01ff` | 41 | 2026-12-09 22:08 |
| `_agent/runs/2026-12-09-跨库与HD3/01_feats.log` | `7edc43618abab4da` | 506 | 2026-12-09 21:54 |
| `_agent/runs/2026-12-09-跨库与HD3/02_feats_build.log` | `bdd0d79984f00456` | 741 | 2026-12-09 21:54 |
| `_agent/runs/2026-12-09-跨库与HD3/03_h_d3.log` | `b59a35cd52183cb8` | 415 | 2026-12-09 21:54 |
| `_agent/runs/2026-12-09-跨库与HD3/04_h_d3_run.log` | `c79293bee59ec43a` | 1870 | 2026-12-09 21:54 |
| `_agent/runs/2026-12-09-跨库与HD3/05_celebdf.log` | `5c0f691b190ba19b` | 1551 | 2026-12-09 21:54 |
| `_agent/runs/2026-12-09-跨库与HD3/06_celebdf_build.log` | `62935a361632e41c` | 876 | 2026-12-09 21:54 |
| `_agent/runs/2026-12-09-跨库与HD3/07_celebdf_verify.log` | `7911748a10b73f1e` | 91 | 2026-12-09 21:54 |
| `_agent/runs/2026-12-09-跨库与HD3/08_selfcheck.log` | `ba119105bfd29af2` | 1382 | 2026-12-09 21:54 |
| `_agent/runs/2026-12-09-跨库与HD3/code_sha.txt` | `e7bce1a1f17671d8` | 42 | 2026-12-09 21:54 |
| `_agent/runs/2026-12-09-跨库与HD3/logs.json` | `04fc0500f23e81b9` | 947 | 2026-12-09 21:54 |
| `_agent/runs/2026-12-10-B13复核包/01_kit.log` | `01bfe3cecdc56791` | 632 | 2026-12-10 11:06 |
| `_agent/runs/2026-12-10-B13复核包/02_ingest.log` | `07c3307a80e8f0b2` | 617 | 2026-12-10 11:26 |
| `_agent/runs/2026-12-10-B13结账器/01_branch.log` | `a4e83d6c408062c9` | 1541 | 2026-12-10 20:43 |
| `_agent/runs/2026-12-10-BD接入口/01_hookup.log` | `ef1e4502ee5c4381` | 1021 | 2026-12-10 15:53 |
| `_agent/runs/2026-12-10-B项处置/01_disposition.log` | `95cfa9654626c57e` | 1592 | 2026-12-10 17:30 |
| `_agent/runs/2026-12-10-CLIP骨干/03_dry_negative_control.log` | `336f869040638c8d` | 1485 | 2026-12-10 00:21 |
| `_agent/runs/2026-12-10-CLIP骨干/04_i20_register.log` | `6d7d908b3662f5eb` | 1944 | 2026-12-10 00:31 |
| `_agent/runs/2026-12-10-CLIP骨干/05_clip_build.log` | `7249060167858df3` | 1034 | 2026-12-10 01:40 |
| `_agent/runs/2026-12-10-CLIP骨干/06_clip_retrieval.log` | `01568d57fbd71249` | 1498 | 2026-12-10 01:40 |
| `_agent/runs/2026-12-10-CLIP骨干/07_proxy_rerun_samecode.log` | `36f1e0310872e72b` | 1606 | 2026-12-10 01:35 |
| `_agent/runs/2026-12-10-C流程端到端/01_e2e.log` | `70c3be098ca9760a` | 1090 | 2026-12-10 14:01 |
| `_agent/runs/2026-12-10-DA4先验标注/01_annotate_fkd.log` | `e5dc1029c3d65d68` | 782 | 2026-12-10 02:34 |
| `_agent/runs/2026-12-10-DA5推理链/01_cot_chains.log` | `caa62b0071743d82` | 1336 | 2026-12-10 03:07 |
| `_agent/runs/2026-12-10-FKD目视抽检/02_visual_audit.log` | `310fc83831281820` | 1975 | 2026-12-10 03:37 |
| `_agent/runs/2026-12-10-G2会签页/01_g2_signoff.log` | `7c61ef51dd696a72` | 2257 | 2026-12-10 03:46 |
| `_agent/runs/2026-12-10-G2补B页/01_role_b.log` | `fdd64ecd6490ddd6` | 1269 | 2026-12-10 14:20 |
| `_agent/runs/2026-12-10-H-D1维度难度/01_dims.log` | `05b144a70c25cc3c` | 600 | 2026-12-10 00:39 |
| `_agent/runs/2026-12-10-H-D1维度难度/02_selfcheck21.log` | `e266122b783f4d96` | 2076 | 2026-12-10 00:44 |
| `_agent/runs/2026-12-10-H-D4配比前提/01_h_d4_premise.log` | `c6ff4b372bc07f2e` | 1977 | 2026-12-10 02:08 |
| `_agent/runs/2026-12-10-H-D4配比前提/02_fix_t3_40_arm.log` | `00979858f1b9c43f` | 404 | 2026-12-10 02:13 |
| `_agent/runs/2026-12-10-HD4臂映射/01_arm_map.log` | `a5b5bf3f4a559637` | 428 | 2026-12-10 14:14 |
| `_agent/runs/2026-12-10-demo输入包/01_demo_fixture.log` | `e885b7c480c788a2` | 858 | 2026-12-10 04:27 |
| `_agent/runs/2026-12-10-docx镜像审计/01_mirror.log` | `b265767de32c4124` | 1290 | 2026-12-10 19:28 |
| `_agent/runs/2026-12-10-p15引用门/01_p15_gate.log` | `db9a93ed0fd045d6` | 676 | 2026-12-10 06:26 |
| `_agent/runs/2026-12-10-pdf数字核对/01_delivery_numbers.log` | `98c1585446ccdeb6` | 1583 | 2026-12-10 22:19 |
| `_agent/runs/2026-12-10-redeliver一条命令/01_redeliver.log` | `8c313869fc734028` | 1461 | 2026-12-10 16:04 |
| `_agent/runs/2026-12-10-交付物清单/01_inventory.log` | `f19a8550d669b086` | 956 | 2026-12-10 15:10 |
| `_agent/runs/2026-12-10-交付表残留数/01_readme.log` | `36fbd013c370cbb2` | 856 | 2026-12-10 15:40 |
| `_agent/runs/2026-12-10-交接骨架/01_handoff.log` | `cd3bc497d1854afe` | 580 | 2026-12-10 06:46 |
| `_agent/runs/2026-12-10-人力路径演练/01_rehearse.log` | `aa8d09be44fcfa21` | 1776 | 2026-12-10 18:49 |
| `_agent/runs/2026-12-10-会签份数入审计/01_audit.log` | `fafc81151c148188` | 1293 | 2026-12-10 15:45 |
| `_agent/runs/2026-12-10-供料骨架补漏/01_handoff.log` | `57e5568b4f06c556` | 1254 | 2026-12-10 19:48 |
| `_agent/runs/2026-12-10-供料骨架重渲/01_resnapshot.log` | `e238d2c032969301` | 969 | 2026-12-10 13:34 |
| `_agent/runs/2026-12-10-入口写实测/01_readme.log` | `1eed50705785422f` | 722 | 2026-12-10 15:35 |
| `_agent/runs/2026-12-10-入口文件体检/01_readme.log` | `e899f2c97494128c` | 746 | 2026-12-10 14:26 |
| `_agent/runs/2026-12-10-冷启动扩到7条/01_cold.log` | `7932f53102f78eec` | 1617 | 2026-12-10 18:38 |
| `_agent/runs/2026-12-10-冷启动扩到7条/09_cold_selfcheck.log` | `6d59f2d9ffee3549` | 6580 | 2026-12-11 00:05 |
| `_agent/runs/2026-12-10-冷启动扩到7条/10_cold8of8.log` | `e20d4966f6b0e61f` | 299 | 2026-12-11 00:09 |
| `_agent/runs/2026-12-10-冷启动演练/01_coldstart.log` | `d02a8085aea9b1dc` | 1460 | 2026-12-10 13:08 |
| `_agent/runs/2026-12-10-到件探针/01_watch.log` | `4c5718bde41b77b5` | 1030 | 2026-12-10 16:13 |
| `_agent/runs/2026-12-10-单章与pptx体检/01_chapter_pdf.log` | `d54a8dc9cb8f8eca` | 833 | 2026-12-10 14:40 |
| `_agent/runs/2026-12-10-命令覆盖到阻塞清单/01_cmds.log` | `597c355738c16290` | 1597 | 2026-12-10 21:24 |
| `_agent/runs/2026-12-10-哈希覆盖/01_hash_coverage.log` | `6dfdb255061b8292` | 470 | 2026-12-10 09:06 |
| `_agent/runs/2026-12-10-复核包不变式/01_selfcontained.log` | `3e081e22503ee597` | 1703 | 2026-12-10 14:57 |
| `_agent/runs/2026-12-10-复核包可移植/01_portable.log` | `f003598e757055fb` | 1355 | 2026-12-10 20:36 |
| `_agent/runs/2026-12-10-复核包回装/01_reinstall.log` | `b1db4f8ade710893` | 1619 | 2026-12-10 20:29 |
| `_agent/runs/2026-12-10-封版新鲜度/01_freshness.log` | `6d25312a88a373b9` | 1904 | 2026-12-10 14:51 |
| `_agent/runs/2026-12-10-报告59节/01_sec59.log` | `e7a39e899a3ebf0a` | 595 | 2026-12-10 13:51 |
| `_agent/runs/2026-12-10-报告59节/02_package_after_sec59.log` | `ffaec981714f1e70` | 397 | 2026-12-10 13:52 |
| `_agent/runs/2026-12-10-报告PDF/01_pdf_convert.log` | `f59914a8175c5b92` | 2240 | 2026-12-10 10:09 |
| `_agent/runs/2026-12-10-报告docx/01_report_docx.log` | `75ead9dcf4b62d22` | 634 | 2026-12-10 05:47 |
| `_agent/runs/2026-12-10-报告docx/02_report_docx_final.log` | `e70d0acef0505780` | 629 | 2026-12-10 05:51 |
| `_agent/runs/2026-12-10-指南与页面一致/01_guide.log` | `1c859bd48f653a04` | 862 | 2026-12-10 15:06 |
| `_agent/runs/2026-12-10-收方文档复演/01_docs_dryrun.log` | `5ad06da33fb45f45` | 867 | 2026-12-10 13:26 |
| `_agent/runs/2026-12-10-收方演练/04_recipient_scope.log` | `f714e6061757d9ee` | 2105 | 2026-12-10 09:04 |
| `_agent/runs/2026-12-10-散文里的会签人数/01_claims.log` | `73a55cdc11d468ac` | 1461 | 2026-12-10 20:58 |
| `_agent/runs/2026-12-10-整本报告/02_full_docx_final.log` | `4369cb651b19c7ac` | 1852 | 2026-12-10 07:11 |
| `_agent/runs/2026-12-10-整本报告/03_full_docx_recheck.log` | `cb6687f2bd9a77c9` | 392 | 2026-12-10 07:11 |
| `_agent/runs/2026-12-10-文档一致性审计/01_doc_audit.log` | `803772d5a6055116` | 2606 | 2026-12-10 05:06 |
| `_agent/runs/2026-12-10-文档一致性审计/02_doc_audit_after_fix.log` | `ee129bd53c9256c8` | 847 | 2026-12-10 05:11 |
| `_agent/runs/2026-12-10-文档一致性审计/03_doc_audit_recheck.log` | `8d56941a0e96edad` | 847 | 2026-12-10 05:12 |
| `_agent/runs/2026-12-10-文档一致性审计/04_doc_audit_final.log` | `64f555d19fad7637` | 194 | 2026-12-10 05:14 |
| `_agent/runs/2026-12-10-文档命令审计/01_doc_commands.log` | `2812414c33a76b65` | 867 | 2026-12-10 08:27 |
| `_agent/runs/2026-12-10-文档命令审计/02_register_book.log` | `f6a30dfa8ad3a5fe` | 1261 | 2026-12-10 08:35 |
| `_agent/runs/2026-12-10-文档命令审计/03_doc_commands_full_coverage.log` | `16009cb280c9acc5` | 1374 | 2026-12-10 08:35 |
| `_agent/runs/2026-12-10-日志exit覆盖率/01_exit.log` | `4d56c11cae4c3b9c` | 1457 | 2026-12-10 15:17 |
| `_agent/runs/2026-12-10-正文口径复查/01_fence.log` | `64980a8a27f71dcd` | 1094 | 2026-12-10 15:03 |
| `_agent/runs/2026-12-10-正文小数溯源/01_derive.log` | `1bb085f14d558418` | 632 | 2026-12-10 21:35 |
| `_agent/runs/2026-12-10-正文小数溯源/02_da1_5x.log` | `4df69ff35b59ad42` | 367 | 2026-12-10 22:18 |
| `_agent/runs/2026-12-10-正文小数溯源/03_body_numbers.log` | `66af6ccae67958d7` | 1161 | 2026-12-10 21:54 |
| `_agent/runs/2026-12-10-派工包再核/01_kit.log` | `69d62f897f10c303` | 1080 | 2026-12-10 15:50 |
| `_agent/runs/2026-12-10-源码包/01_package.log` | `63e95d2f23fa2ee1` | 839 | 2026-12-10 07:26 |
| `_agent/runs/2026-12-10-源码包/02_package_recipient.log` | `80f9941306d9bb1b` | 41645 | 2026-12-10 07:27 |
| `_agent/runs/2026-12-10-源码包/03_package_recipient2.log` | `2d74e12081c04c0b` | 41232 | 2026-12-10 07:28 |
| `_agent/runs/2026-12-10-源码包/04_package_recipient3.log` | `a0626768b46d316f` | 698 | 2026-12-10 07:29 |
| `_agent/runs/2026-12-10-源码包/05_package_final.log` | `d2411778512b7beb` | 1045 | 2026-12-10 07:30 |
| `_agent/runs/2026-12-10-源码包/06_package_book.log` | `f9880cff586ed4ce` | 1340 | 2026-12-10 07:32 |
| `_agent/runs/2026-12-10-源码包清单/01_code_manifest.log` | `2989d4e1ff1466b8` | 2293 | 2026-12-10 04:48 |
| `_agent/runs/2026-12-10-源码包重建/01_package.log` | `0a86047ea156fefb` | 1322 | 2026-12-10 13:40 |
| `_agent/runs/2026-12-10-现算页入审计/01_audit.log` | `274ecf0342abda1a` | 1339 | 2026-12-10 18:06 |
| `_agent/runs/2026-12-10-生成物追平/01_regen.log` | `2b305c4790f37553` | 999 | 2026-12-10 14:34 |
| `_agent/runs/2026-12-10-盲判页加固/01_kit_persist.log` | `8895c61a50614bca` | 1068 | 2026-12-10 13:57 |
| `_agent/runs/2026-12-10-盲判页进度/01_dup_fix.log` | `9e9f25498136a0fb` | 676 | 2026-12-10 14:39 |
| `_agent/runs/2026-12-10-盲判页键盘/01_keys.log` | `7196ef9cd02edec2` | 937 | 2026-12-10 14:43 |
| `_agent/runs/2026-12-10-盲判顺序/01_order.log` | `8f5aefcddcdeb3ce` | 1460 | 2026-12-10 20:10 |
| `_agent/runs/2026-12-10-真权重复现/01_clip_l14_features.log` | `dca32904ffaf8b09` | 7854 | 2026-12-10 23:02 |
| `_agent/runs/2026-12-10-真权重复现/02_effort_features.log` | `c58f90a74458a478` | 4124 | 2026-12-10 23:06 |
| `_agent/runs/2026-12-10-真权重复现/03_table.log` | `c96dbcc12a62dbd6` | 1362 | 2026-12-10 23:07 |
| `_agent/runs/2026-12-10-真权重复现/04_gap.log` | `f5afbdbdf7304dd8` | 302 | 2026-12-10 23:09 |
| `_agent/runs/2026-12-10-真权重复现/05_manifest.log` | `949c04a7b49555b3` | 1192 | 2026-12-10 23:43 |
| `_agent/runs/2026-12-10-空目录复现/01_cold.log` | `04027c64944a1f88` | 2057 | 2026-12-10 15:34 |
| `_agent/runs/2026-12-10-答辩数据侧页/01_deck_build.log` | `d76acfdfee9d2509` | 661 | 2026-12-10 06:06 |
| `_agent/runs/2026-12-10-答辩数据侧页/02_deck_final.log` | `605f35684c91216e` | 759 | 2026-12-10 06:07 |
| `_agent/runs/2026-12-10-答辩页数字审计/01_deck.log` | `511ae2164c9724a8` | 1508 | 2026-12-10 19:07 |
| `_agent/runs/2026-12-10-签字人演练/01_signer_dryrun.log` | `79c9afd920fd6768` | 1269 | 2026-12-10 10:45 |
| `_agent/runs/2026-12-10-签字页免环境锚点/01_anchor.log` | `7d36893ab9b122fa` | 641 | 2026-12-10 14:11 |
| `_agent/runs/2026-12-10-签字页拆分/01_split.log` | `de7cfa2d47560f28` | 936 | 2026-12-10 08:06 |
| `_agent/runs/2026-12-10-签字页拆分/02_split_guarded.log` | `6bb7e98429393af3` | 1100 | 2026-12-10 08:07 |
| `_agent/runs/2026-12-10-签字页拆分/03_signoff_book.log` | `5b04d769b38da1bb` | 1627 | 2026-12-10 08:35 |
| `_agent/runs/2026-12-10-签字页进审计/01_hashscope.log` | `ef354bd5b85af4c2` | 2107 | 2026-12-10 21:12 |
| `_agent/runs/2026-12-10-角色人数清点/01_scanned_counts.log` | `86c846b67ded268d` | 785 | 2026-12-10 14:24 |
| `_agent/runs/2026-12-10-证据定位索引/01_index.log` | `f03bb447e4bb6d7a` | 1826 | 2026-12-10 17:48 |
| `_agent/runs/2026-12-10-语法门与报告供料/01_syntax_gate.log` | `f8f6d157335b5ef3` | 866 | 2026-12-10 05:26 |
| `_agent/runs/2026-12-10-资产到货核对/01_assets.log` | `f2ee36963b1364fd` | 2470 | 2026-12-10 22:43 |
| `_agent/runs/2026-12-10-跨页口径/01_crosspage.log` | `cb252285e0fe8743` | 958 | 2026-12-10 15:14 |
| `_agent/runs/2026-12-10-阻塞清单/01_blockers.log` | `9277d7f78e36c4b6` | 1391 | 2026-12-10 15:13 |
| `_agent/runs/2026-12-10-阻塞清单补命令/01_blockers.log` | `6268a2660891fa87` | 1144 | 2026-12-10 16:09 |
| `_agent/runs/2026-12-10-阻塞项分诊/00_locatable_measure.log` | `0b53a788d571ba2d` | 500 | 2026-12-10 04:08 |
| `_agent/runs/2026-12-10-阻塞项分诊/01_triage.log` | `c502cbcc6abdd42c` | 864 | 2026-12-10 04:07 |
| `_agent/runs/2026-12-10-预算复审/01_budget_review.log` | `c8b1608a8f4a9e4e` | 904 | 2026-12-10 08:35 |
| `_agent/runs/2026-12-10-预算复审/02_package_refresh.log` | `589b657be8ab2ba0` | 825 | 2026-12-10 08:35 |
| `_agent/runs/2026-12-11-B13包体检/70_kits.log` | `a85352f37e948ae9` | 534 | 2026-12-11 08:48 |
| `_agent/runs/2026-12-11-B13包体检/71_gate.log` | `6d2cc58c010f4f8e` | 373 | 2026-12-11 09:00 |
| `_agent/runs/2026-12-11-B13拆批/20_batches.log` | `15fd7761e972fd88` | 3099 | 2026-12-11 01:23 |
| `_agent/runs/2026-12-11-B13拆批/21_gate.log` | `70597cce38baae88` | 328 | 2026-12-11 01:29 |
| `_agent/runs/2026-12-11-不留空/80_items.log` | `cf945e85aa8bbda6` | 521 | 2026-12-11 09:08 |
| `_agent/runs/2026-12-11-不留空/81_gate.log` | `e224727ddf37b02c` | 417 | 2026-12-11 09:19 |
| `_agent/runs/2026-12-11-交接就绪/12_handoff.log` | `dc32da8e6ec8fb9c` | 2217 | 2026-12-11 00:53 |
| `_agent/runs/2026-12-11-交接就绪/13_gate.log` | `cb8ea29d4353b81b` | 468 | 2026-12-11 01:00 |
| `_agent/runs/2026-12-11-交接就绪/14_cold8of8.log` | `485328c86cc24d62` | 488 | 2026-12-11 01:16 |
| `_agent/runs/2026-12-11-交接就绪/33_deck7.log` | `16482e9f8ca37f29` | 433 | 2026-12-11 02:00 |
| `_agent/runs/2026-12-11-仪器索引/60_index.log` | `536a5bc72d76e9c1` | 505 | 2026-12-11 08:07 |
| `_agent/runs/2026-12-11-仪器索引/61_gate.log` | `86eb5919215de51d` | 405 | 2026-12-11 08:16 |
| `_agent/runs/2026-12-11-会签清单/90_sheet.log` | `ce55d6b9f2f677ac` | 798 | 2026-12-11 09:47 |
| `_agent/runs/2026-12-11-会签清单/91_gate.log` | `1d6e1cf08303d5b6` | 404 | 2026-12-11 09:55 |
| `_agent/runs/2026-12-11-供料单现算/140_supply.log` | `8db4719175d20eb4` | 3581 | 2026-12-11 11:30 |
| `_agent/runs/2026-12-11-供料单现算/141_gate.log` | `16dbc6012a22e3a3` | 441 | 2026-12-11 11:35 |
| `_agent/runs/2026-12-11-供料补齐/50_handoff.log` | `b708f68c623d691a` | 187 | 2026-12-11 02:29 |
| `_agent/runs/2026-12-11-供料补齐/51_gate.log` | `c95ebde0f6701ca3` | 400 | 2026-12-11 02:36 |
| `_agent/runs/2026-12-11-假绿扫描/130_traps.log` | `be4cf484f915757b` | 644 | 2026-12-11 11:10 |
| `_agent/runs/2026-12-11-假绿扫描/131_gate.log` | `e8d9650887354853` | 363 | 2026-12-11 11:14 |
| `_agent/runs/2026-12-11-包可跑性/180_pkg.log` | `477da178ed6c822b` | 2107 | 2026-12-11 12:49 |
| `_agent/runs/2026-12-11-包可跑性/181_gate.log` | `8cf8995d55763e91` | 452 | 2026-12-11 13:24 |
| `_agent/runs/2026-12-11-口播稿/110_script.log` | `3745f453160eaf71` | 768 | 2026-12-11 10:27 |
| `_agent/runs/2026-12-11-口播稿/111_gate.log` | `2d11c94609695e7a` | 350 | 2026-12-11 10:31 |
| `_agent/runs/2026-12-11-局限核对/120_limits.log` | `7845f5cea1aea6c1` | 1725 | 2026-12-11 10:48 |
| `_agent/runs/2026-12-11-局限核对/121_gate.log` | `83bfe6a5f009a071` | 323 | 2026-12-11 10:53 |
| `_agent/runs/2026-12-11-库里说明/30_readme.log` | `d33319efbfc5c814` | 4056 | 2026-12-11 01:35 |
| `_agent/runs/2026-12-11-库里说明/31_gate.log` | `856ff19f6c6a6bcf` | 381 | 2026-12-11 01:38 |
| `_agent/runs/2026-12-11-库里说明/32_cold8.log` | `b669decc8699fc4c` | 865 | 2026-12-11 01:56 |
| `_agent/runs/2026-12-11-数字溯源/170_trace.log` | `991639848cba17f6` | 879 | 2026-12-11 12:26 |
| `_agent/runs/2026-12-11-数字溯源/171_gate.log` | `fc87ff4029b80657` | 371 | 2026-12-11 12:31 |
| `_agent/runs/2026-12-11-答辩物料数/160_materials.log` | `f526ebc2a4548f62` | 1631 | 2026-12-11 12:06 |
| `_agent/runs/2026-12-11-答辩物料数/161_final.log` | `138bc53a27d0cb04` | 640 | 2026-12-11 12:07 |
| `_agent/runs/2026-12-11-答辩物料数/162_gate.log` | `227014cea6585535` | 471 | 2026-12-11 12:18 |
| `_agent/runs/2026-12-11-答辩问答/40_qa.log` | `d3485a17f8ed1e3b` | 514 | 2026-12-11 02:14 |
| `_agent/runs/2026-12-11-答辩问答/41_gate.log` | `c76c35c49dc37784` | 362 | 2026-12-11 02:20 |
| `_agent/runs/2026-12-11-答辩页真骨干/11_deck_bb.log` | `ec2144d4ae6a74e2` | 208 | 2026-12-11 00:41 |
| `_agent/runs/2026-12-11-角色B复核/b_recheck_clip_check.log` | `c85f7bd983846659` | 398 | 2026-12-11 18:58 |
| `_agent/runs/2026-12-11-角色任务清单/190_tasks.log` | `b5dee7e66778805a` | 372 | 2026-12-11 14:00 |
| `_agent/runs/2026-12-11-链正文/100_chains.log` | `f1f14631f674dbfe` | 1953 | 2026-12-11 10:13 |
| `_agent/runs/2026-12-11-链正文/101_gate.log` | `61dff76106910d3f` | 677 | 2026-12-11 10:19 |
| `_agent/runs/2026-12-11-链状态核对/150_claims.log` | `87cb611e3eaead63` | 911 | 2026-12-11 11:49 |
| `_agent/runs/2026-12-11-链状态核对/151_gate.log` | `5db81ca2e78625cd` | 338 | 2026-12-11 11:55 |
| `_agent/runs/2026-12-22-B13三批回收/docnums.log` | `83f8068905850074` | 110 | 2026-12-22 21:30 |
| `_agent/runs/2026-12-22-B13三批回收/merge.log` | `93266e3d2a705322` | 289 | 2026-12-22 21:23 |

## G 仪器代码

| 文件 | sha256_16 | 大小(B) | mtime |
|---|---|---|---|
| `05_代码与实验/data/annotate_fkd.py` | `ae4a4132a07897eb` | 7838 | 2026-12-11 19:33 |
| `05_代码与实验/data/audit_asset_fkd.py` | `989b9b20938cd352` | 9762 | 2026-12-11 19:33 |
| `05_代码与实验/data/audit_body_numbers.py` | `a574680061542455` | 10006 | 2026-12-10 22:01 |
| `05_代码与实验/data/audit_chain_claims.py` | `4981955cd3e390aa` | 11668 | 2026-12-11 11:48 |
| `05_代码与实验/data/audit_deck_numbers.py` | `c268a600a836a3ac` | 6867 | 2026-12-10 19:06 |
| `05_代码与实验/data/audit_defense_materials.py` | `b1a721e592a1a1dc` | 6268 | 2026-12-11 12:06 |
| `05_代码与实验/data/audit_delivery_numbers.py` | `4a666c4a090d56a8` | 7602 | 2026-12-10 22:13 |
| `05_代码与实验/data/audit_doc_commands.py` | `8fb9fcd409735f44` | 12363 | 2026-12-10 21:23 |
| `05_代码与实验/data/audit_doc_consistency.py` | `155d6b3936bc71b8` | 27411 | 2026-12-11 19:33 |
| `05_代码与实验/data/audit_docx_mirror.py` | `635405c24b84903f` | 5907 | 2026-12-10 19:27 |
| `05_代码与实验/data/audit_p15_citation.py` | `1be3be1a49a6619d` | 7405 | 2026-12-11 11:05 |
| `05_代码与实验/data/audit_selftest_traps.py` | `453ea5c4d5986b34` | 7495 | 2026-12-11 11:06 |
| `05_代码与实验/data/audit_stats.py` | `4253fc9189e8d18b` | 3125 | 2026-12-09 22:07 |
| `05_代码与实验/data/b13_branch.py` | `4fd0c95f214233e4` | 11105 | 2026-12-10 20:42 |
| `05_代码与实验/data/build_b13_batches.py` | `2d8dbe7aeb268b69` | 13632 | 2026-12-11 01:18 |
| `05_代码与实验/data/build_b13_kit.py` | `5a874ec97e30e179` | 14817 | 2026-12-10 20:36 |
| `05_代码与实验/data/build_celebdf_subset.py` | `1a246468e69ee799` | 14477 | 2026-12-11 19:33 |
| `05_代码与实验/data/build_code_manifest.py` | `6ef8bf48e8c6c9d8` | 10339 | 2026-12-11 11:05 |
| `05_代码与实验/data/build_code_package.py` | `bade1d5cd4ba0ee1` | 22538 | 2026-12-11 12:50 |
| `05_代码与实验/data/build_cot_chains.py` | `8ba1e45f1613c2ac` | 13305 | 2026-12-11 10:08 |
| `05_代码与实验/data/build_deck_data_pages.py` | `a3a65e94d916e4e4` | 18605 | 2026-12-11 11:05 |
| `05_代码与实验/data/build_defense_qa.py` | `8d0b7357d7c2318b` | 14007 | 2026-12-11 02:06 |
| `05_代码与实验/data/build_defense_script.py` | `1a12d881c276e4cb` | 8265 | 2026-12-11 10:26 |
| `05_代码与实验/data/build_demo_fixture.py` | `374081cb8422c577` | 10731 | 2026-12-11 19:33 |
| `05_代码与实验/data/build_evidence_index.py` | `5935b7c0b317e88b` | 5169 | 2026-12-10 17:47 |
| `05_代码与实验/data/build_fcot.py` | `b66135518f604a33` | 14333 | 2026-12-09 21:24 |
| `05_代码与实验/data/build_fkd.py` | `785a1a0ca168c927` | 9075 | 2026-12-09 20:58 |
| `05_代码与实验/data/build_fkd_manifest.py` | `e1801144e0a7c748` | 11236 | 2026-12-11 20:34 |
| `05_代码与实验/data/build_gaps.py` | `83807719350b7b71` | 9561 | 2026-12-11 20:34 |
| `05_代码与实验/data/build_hd4_supply.py` | `cb6b408010a76d5f` | 13722 | 2026-12-11 19:32 |
| `05_代码与实验/data/build_literature.py` | `424c884d7041950b` | 22243 | 2026-12-11 20:34 |
| `05_代码与实验/data/build_progress_card.py` | `f1f23264c47e7a34` | 3774 | 2026-12-22 21:33 |
| `05_代码与实验/data/build_report_docx.py` | `a137b30c8ba2d0c3` | 13238 | 2026-12-11 11:05 |
| `05_代码与实验/data/build_report_full_docx.py` | `2de7b0ef5678ca30` | 13759 | 2026-12-11 11:05 |
| `05_代码与实验/data/build_role_tasks.py` | `96e038a98aa10ff5` | 19455 | 2026-12-11 18:46 |
| `05_代码与实验/data/build_signoff_sheet.py` | `f2b3cbd77b67a790` | 11223 | 2026-12-11 11:05 |
| `05_代码与实验/data/build_split_ffpp.py` | `65e28ad14bfee4e0` | 8510 | 2026-12-09 20:42 |
| `05_代码与实验/data/build_split_identity.py` | `bfc146b801488ad3` | 14258 | 2026-12-09 21:13 |
| `05_代码与实验/data/build_status_views.py` | `3e1706d3dd7c3f5d` | 13052 | 2026-12-22 21:33 |
| `05_代码与实验/data/check_b13_kits.py` | `699be41a1ae9c2ce` | 9455 | 2026-12-11 08:30 |
| `05_代码与实验/data/check_handoff_ready.py` | `1873a436fe834d06` | 20336 | 2026-12-11 20:34 |
| `05_代码与实验/data/check_limits_claims.py` | `162532415e5efa6e` | 10199 | 2026-12-11 10:47 |
| `05_代码与实验/data/check_open_items.py` | `96fe560974057c99` | 7401 | 2026-12-11 09:06 |
| `05_代码与实验/data/check_package_runnable.py` | `5499bcafdc7dedf5` | 6569 | 2026-12-11 19:32 |
| `05_代码与实验/data/clip_baseline.py` | `c7a1171553878038` | 12437 | 2026-12-11 11:05 |
| `05_代码与实验/data/close_round.py` | `7007deee3a2f0d03` | 6634 | 2026-12-22 21:45 |
| `05_代码与实验/data/contract_lint.py` | `6e2c3ad2dca0a899` | 16154 | 2026-12-09 21:21 |
| `05_代码与实验/data/cross_domain_retrieval.py` | `2f0daa51a48042ad` | 16132 | 2026-12-10 01:28 |
| `05_代码与实验/data/data_tools.py` | `f49931be2a41b1b7` | 19238 | 2026-12-09 21:15 |
| `05_代码与实验/data/dim_difficulty.py` | `413dadccdc8dd68b` | 12743 | 2026-12-10 00:39 |
| `05_代码与实验/data/exp_real_backbone_retrieval.py` | `8294a3d254207f34` | 5724 | 2026-12-11 19:33 |
| `05_代码与实验/data/fcot_h_d4.py` | `b7377fdefb30f51a` | 14129 | 2026-12-10 02:08 |
| `05_代码与实验/data/fcot_stats.py` | `c6f1199fcba5cce2` | 16908 | 2026-12-09 21:26 |
| `05_代码与实验/data/feature_ablation.py` | `05cf7f39f270b219` | 13441 | 2026-12-10 00:21 |
| `05_代码与实验/data/fetch_resume.py` | `c671d940c8ed62fd` | 4307 | 2026-12-09 21:38 |
| `05_代码与实验/data/fig_h_d3.py` | `de6c05de535d17cf` | 6947 | 2026-12-10 00:07 |
| `05_代码与实验/data/fix_t3_40_arm.py` | `378a7e1928b4b096` | 3144 | 2026-12-10 02:12 |
| `05_代码与实验/data/frame_vs_video_split.py` | `2c8042b7562698c9` | 14040 | 2026-12-09 20:47 |
| `05_代码与实验/data/freeze_artifact.py` | `06ad5d645163970d` | 6583 | 2026-12-11 11:06 |
| `05_代码与实验/data/freeze_ledger.py` | `1d51965dde856915` | 4079 | 2026-12-10 03:38 |
| `05_代码与实验/data/h_d2_leak_auc.py` | `21ee657e296fe627` | 15686 | 2026-12-09 23:09 |
| `05_代码与实验/data/hf_fetch.py` | `a3a73910ec46ad11` | 8911 | 2026-12-09 21:19 |
| `05_代码与实验/data/ingest_b13_judgments.py` | `bd348525f877e399` | 16557 | 2026-12-22 21:08 |
| `05_代码与实验/data/label_audit.py` | `870bbe74c1dab1f3` | 8382 | 2026-12-09 20:03 |
| `05_代码与实验/data/leak_check.py` | `81ace30fccc04e58` | 6638 | 2026-12-09 20:04 |
| `05_代码与实验/data/ledger_add.py` | `ac14087fb800a0b9` | 17170 | 2026-12-09 21:35 |
| `05_代码与实验/data/log_and_ledger.py` | `c095906ee15e8788` | 6842 | 2026-12-11 19:33 |
| `05_代码与实验/data/log_and_ledger_batch2.py` | `b082901516abcc02` | 8322 | 2026-12-11 19:33 |
| `05_代码与实验/data/log_and_ledger_batch3.py` | `41f02f427f5ae589` | 5240 | 2026-12-09 22:08 |
| `05_代码与实验/data/log_and_ledger_batch4.py` | `28aefee2fc2dfce3` | 3562 | 2026-12-09 22:08 |
| `05_代码与实验/data/log_and_ledger_batch5.py` | `450bbd6e7abce55f` | 3235 | 2026-12-09 22:23 |
| `05_代码与实验/data/make_trace.py` | `3ea4efff1b4c23dc` | 13096 | 2026-12-11 19:33 |
| `05_代码与实验/data/paper_numbers.py` | `1f0eea277e00bf27` | 28970 | 2026-12-10 23:19 |
| `05_代码与实验/data/paths.py` | `c8dee1e7160a66f8` | 2876 | 2026-12-11 19:33 |
| `05_代码与实验/data/redeliver.py` | `0a81041116e37f9e` | 8916 | 2026-12-10 23:55 |
| `05_代码与实验/data/render_g2_signoff.py` | `17cef1c8cf361cad` | 23834 | 2026-12-11 13:46 |
| `05_代码与实验/data/render_handoff.py` | `02f091d5b30d1e97` | 6753 | 2026-12-09 23:20 |
| `05_代码与实验/data/render_hd4_doc.py` | `7081261c02675ba4` | 6589 | 2026-12-11 19:33 |
| `05_代码与实验/data/render_instrument_index.py` | `ddd01f92574a001d` | 5119 | 2026-12-11 03:05 |
| `05_代码与实验/data/render_ledger_snapshot.py` | `e67c1ef1f3156dce` | 13642 | 2026-12-11 11:05 |
| `05_代码与实验/data/render_proto_freeze.py` | `f0c27bb670b3e798` | 4611 | 2026-12-09 22:28 |
| `05_代码与实验/data/render_review_disposition.py` | `553a8b7d8e0471c4` | 11049 | 2026-12-10 21:22 |
| `05_代码与实验/data/retrieval_eval.py` | `2f7abf67add86f83` | 12764 | 2026-12-09 20:15 |
| `05_代码与实验/data/retrieval_features.py` | `988ad04410776f34` | 15652 | 2026-12-11 19:33 |
| `05_代码与实验/data/run_gate.py` | `7e8f3e5db79fbccc` | 4273 | 2026-12-09 23:36 |
| `05_代码与实验/data/sample_visual_audit.py` | `15e6dcf2c41b7a00` | 2391 | 2026-12-11 19:33 |
| `05_代码与实验/data/selfcheck.py` | `4e744b91b6f54fbf` | 13661 | 2026-12-22 21:45 |
| `05_代码与实验/data/trace_number.py` | `5ce2411eef158fcb` | 7334 | 2026-12-11 12:25 |
| `05_代码与实验/data/visual_audit_fkd.py` | `e958d076de2cf65e` | 12220 | 2026-12-11 11:05 |
| `05_代码与实验/data/watch_deliveries.py` | `2907311c00095e41` | 4887 | 2026-12-10 16:13 |

## J 文献与缺口（G1）

| 文件 | sha256_16 | 大小(B) | mtime |
|---|---|---|---|
| `03_计划/03-experiments-proto-v2.md` | `b5a9dfa7328ed3f7` | 9286 | 2026-12-09 22:28 |
| `docs/data-handoff-checklist.md` | `0deae58a1d69170a` | 2696 | 2026-12-09 23:20 |
| `docs/gaps.md` | `bc71ba9b1af6e0aa` | 22220 | 2026-12-11 20:34 |
| `docs/h-d3-ablation.md` | `c40e00f892bf3a10` | 6475 | 2026-12-10 00:33 |
| `docs/literature.json` | `4b8ccd0b4dd59257` | 31819 | 2026-12-11 20:34 |

## H 数据来源清单

| 文件 | sha256_16 | 大小(B) | mtime |
|---|---|---|---|
| `../数据集/ffpp_c23/meta/DATASET_README.md` | `f4877d627389e635` | 8723 | 2026-12-09 20:25 |
| `../数据集/ffpp_c23/splits/_derived_video_ids.json` | `4577a8c7bc8693b1` | 7051 | 2026-12-09 20:37 |
| `../数据集/ffpp_c23/splits/test.json` | `886f5a0da623c258` | 2102 | 2026-12-09 20:37 |
| `../数据集/ffpp_c23/splits/train.json` | `e59386911255e6fb` | 10802 | 2026-12-09 20:36 |
| `../数据集/ffpp_c23/splits/val.json` | `b48cc511f66938e0` | 2102 | 2026-12-09 20:36 |
| `../数据集/sowaiba/filelist_400pairs.txt` | `c1dee96e57f05e30` | 16798 | 2026-12-09 20:57 |
| `../数据集/sowaiba/sowaiba_index_400.csv` | `20aea0dd258d3fb6` | 57855 | 2026-12-09 21:12 |
| `../数据集/sujay_dfd/_stats.json` | `5ea8a77f98a028d9` | 293 | 2026-12-09 20:45 |
| `../数据集/sujay_dfd/filelist.txt` | `3461f93c02ace9dd` | 70390 | 2026-12-09 20:38 |

## §Z 与其他冻版文件的关系

| 文件 | 管什么 | 与 trace.md 的边界 |
|---|---|---|
| `docs/trace-data.md` | 5 个 split 的冻版清单（哈希内嵌在 JSON 里） | 只管 split，且哈希在 artifact 内可自证；本表另有独立的一行 |
| `docs/trace-data-h2.md` | H-D2 两件 split 的冻版 | 同上 |
| `docs/trace-data-fkd.md` | FKD + F-CoT 四件的冻版 | 同上 |
| `docs/trace.md`（本文件） | **全底座**：产物 + 日志 + 台账 + 代码 + 来源清单 | 唯一覆盖运行日志与仪器代码的表 |

**三处哈希不冲突，但要一致**：同一文件在 trace-data*.md 与 trace.md 里的 `sha256_16`
必须相同。`docs/trace-data.md` 里那个是「嵌在 JSON 内的自证哈希」，
本表的是「对磁盘字节的哈希」，前者由 `data_tools.py verify-hash` 校验，
后者由 `make_trace.py --verify` 校验。


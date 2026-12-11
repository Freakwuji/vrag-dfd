# 上传与远程

> 这些脚本是早期按 `paper_repro/` 布局写的；当前项目已改为 `training/`、`evaluation/` 等顶层分类，运行前请把脚本里的 `paper_repro` 路径改成对应新目录。

| 脚本 | 作用 |
|---|---|
| `upload_data_parts.py` | cap8 图片分 tar 上传 HF 数据集 |
| `upload_stage2v2.py` / `upload_stage2v2_part2.py` | Stage2 pilot 权重上传/续传 |
| `make_cap8_package.py` / `make_eval_only_package.py` / `make_upload_package.py` | 打包 cap8/评估/小文件 |
| `ssh_exec.py` | paramiko 远程 exec/put/bg（`SSH_PASS` 环境变量） |

> token/密码只从环境变量读，不写进文件；上传后建议轮换 HF token。

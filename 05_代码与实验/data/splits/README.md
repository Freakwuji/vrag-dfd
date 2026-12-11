# splits 目录说明

**当前有效文件（冻版哈希见 ../docs/trace-data*.md）**

| 文件 | 是什么 | 用在哪 |
|---|---|---|
| `split_v1_ffpp.json` | **FF++ 官方划分**（360/70/70 对，视频级+源级交集全 0） | P4 的主划分；DA2/DA3 |
| `split_v1_video_level.json` | 223,919 帧上按官方清单的**视频级**划分 | H-D2 的干净侧 |
| `split_v1_frame_level.json` | 同一批帧的**帧级随机**划分（被批判的做法） | H-D2 的脏侧 |
| `h_d2_leak.json` | 两种划分的泄漏量化（0.00% vs 100.00%） | `docs/h-d2-leak.md` |
| `split_v1_sowaiba.json` | 400 对配对集的**身份级**划分（280/40/80 身份） | DA4；两通道均干净 |
| `manifest_sowaiba.jsonl` | 上一行 split 的逐图清单（给 A 的 JSONL） | 交接给 A |
| `manifest_v1.jsonl` | 5,352 行 Sowaiba metadata 的身份划分清单 | 参考 |
| `split_v1_identity.json` | 5,352 行上的身份划分（**可用身份只剩 53/5299**，已声明该数据不支持身份级划分） | 反假设实测 |

**`_superseded/`**：旧骨架（`skeleton-no-data`），保留仅供参考，**不要用**。

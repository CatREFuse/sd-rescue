# 清单与完整像素解码

`recovery_audit.py` 使用 Python 3.10+。`inventory` 仅依赖标准库；`verify` 按文件类型调用 Pillow 或 rawpy，JPEG 还调用 PATH 中的 libjpeg-turbo `djpeg -strict`。没有依赖时保留明确的未验证状态，不自动安装、删除或修改照片。

在 [固定工作流](workflow.md) 中，第 1 步使用不加 `--hash` 的 inventory，第 2 步使用 verify 并结合镜像分析，第 3 步选择备份目的地后另行复制、回写时间和校验。`--output` 是本轮扫描报告目录，不代表已经选择最终备份目录。

## 准备与运行

使用健康介质上的普通文件副本。输出目录必须尚不存在，并处于源目录树外。保持子目录，避免同名照片相互覆盖；符号链接、Windows reparse point 和非普通文件会被拒绝或逐项列为 excluded。不要用该脚本代替设备成像或文件复制。

按需建立虚拟环境并安装 `Pillow rawpy`；安装来源与平台要求见 [tools.md](tools.md)。以虚拟环境中的 Python 执行：

```sh
python scripts/recovery_audit.py inventory --source "exported photos" --output "inventory run"
python scripts/recovery_audit.py inventory --source "exported photos" --output "hashed inventory" --hash
python scripts/recovery_audit.py verify --source "recovery candidates" --output "verification run" --timeout 180
```

`--hash` 为 inventory 增加 SHA-256；verify 总是计算哈希。哈希与解码会读取完整文件，因此对不稳定原卡应完成成像后再验证副本。`--timeout` 限制每个解码进程，超时会终止其进程树；它不限制清单遍历、文件系统读取或哈希所需时间，也不构成硬内存沙箱。大画幅 RAW 显影可能需要数 GB 内存；脚本串行解码。

## 输出与状态

每次运行生成 `manifest.json`、`files.csv` 和 `needs_attention.csv`。JSON 为权威记录，CSV 是便于查看的投影，不能反向作为原文件身份依据。CSV 按文本导入，文件名可能包含电子表格公式字符。每个文件后原子更新 JSON；中断保留已做记录，`complete: false` 代表本轮未遍历完成。再验证使用新目录，不将一次运行与旧结果混合。

| 状态 | 含义 |
|---|---|
| inventoried | 仅登记，未执行像素验证 |
| decode_pass | 本轮解码和配置的辅助检查通过；尚需来源、全画幅及内容检查 |
| empty | 当前副本为 0 字节，需回到镜像查数据 |
| decode_failed | 解码器报告错误；记录原错误，继续定位原因 |
| needs_review | 存在警告、区段越界或 JPEG 严格检查不可用 |
| unsupported | 此辅助工具/解码器不支持，或识别数据损坏；换合适解析器核查 |
| verification_unavailable | 依赖缺失或子进程异常，不能据此判坏 |
| timeout | 本轮解码未在时限内结束 |
| changed_during_check | 输入大小、身份或修改时间变化，本轮证据无效 |
| io_error | 文件读取失败 |
| excluded | 链接、reparse point 或非普通文件未读取 |

退出码 0 表示本轮条目均 inventoried/decode_pass；2 表示有需关注项或命令参数错误。不存在文件的空目录可以完成遍历，但没有照片恢复成果。检查 JSON 的 `complete` 和 counts，不只检查退出码。任何 unexpected traceback/中断都需处理，不能当作完成。

脚本不能发现已被外部改名后伪装的原件，不能将未知的全文件字节与原件比较，也不检查卡片健康。运行前后大小/修改时间/文件身份比对能发现常规变化，但不是对故意恢复时间戳的并发修改的防护；分析输入应保持稳定只读。

## 验证做了什么

Pillow 的 `verify()` 后重新打开，并对每帧执行 `load()`；禁用截断容错。JPEG 严格解压将所有警告视为失败，记录退出码和标准错误。Pillow 与 djpeg 可能都使用 libjpeg，因此不称为两个独立解码实现。MPO 等多帧容器由 Pillow 逐帧读取；`djpeg` 通常只处理首个 JPEG，MPO 一律标为 needs_review。必须按 MP Index 验证各帧范围、抽取每个原始 JPEG 并分别严格解码后，才能在最终清单升级状态；不要重新编码图片来掩盖原始帧错误。

RAW 用 rawpy/LibRaw 解包像素并执行不缩小、不旋转的 16-bit 全尺寸显影，记录传感器、有效像素与渲染尺寸以及版本。经典 RAF 另记录主头三个区段的偏移/长度并做边界检查；其他 RAF 变种仍需格式专用分析，不能由这项检查替代全部容器验证。脚本不保存显影图，不修改原始像素。手工核查与原图尺寸预期、压缩条带、裁切和重组来源仍不可省略。

未覆盖的文件格式使用对应解码器，不能把 unknown extension 写成永久损坏。文件扩展名只是分派线索，必要时通过 ExifTool/文件签名识别真实格式后，对工作副本使用正确解析路径。

## 日期与名称

记录完整相对路径、原始大小、mtime 纳秒值及可读取的 birth time。优先采用整数 birth time，只有浮点 API 时明确标为近似值；Linux 未暴露 birth time 时记录 null，不使用 POSIX ctime 冒充。此脚本不会复制照片或回写时间。

需要精确保真时，在采集清单中通过平台原生 API 另取创建时间的整数值和精度；按照 [platforms.md](platforms.md) 执行保真复制、时间回写及原生回读。目的文件系统不能表达的时间仍保存在最终清单，明确 `creation_time_preserved: false`，不能仅因文件名和 mtime 一致就声称所有日期不变。

# 镜像片段搜索

`scan_fragments.py` 对本地普通镜像文件进行精确字节搜索。它只以 `rb` 打开输入，不接受原始设备、目录、符号链接或 Windows reparse point/junction（包括祖先目录），也不会修补或生成照片。所有偏移均相对于镜像文件第 0 字节；分区镜像与整盘镜像必须自行区分。

Python 3.10 及以上，仅使用标准库，代码适用于 Windows、WSL、Linux 和 macOS。Windows 可将示例中的 `python3` 换成 `py -3`。WSL 使用已有普通镜像文件，不将挂载盘符当作完整物理卡。

## 使用

准备 `patterns.json`，内容为 1–32 个 `{ "id": "标识", "hex": "连续十六进制" }` 对象。每个特征长 16–4096 字节，ID 唯一；用已确认来自目标照片的高辨识片段，避免全零或重复数据。

```json
[
  {"id":"example-fragment","hex":"00112233445566778899aabbccddeeff"}
]
```

```sh
python3 scripts/scan_fragments.py --image card.img --patterns patterns.json --output scan-run
python3 scripts/scan_fragments.py --image card.img --patterns patterns.json --output scan-part --max-bytes 1073741824
python3 scripts/scan_fragments.py --image card.img --patterns patterns.json --output scan-part --resume
```

新扫描要求输出目录不存在，父目录已经存在。续扫必须显式传入 `--resume`，图像身份和规范化后的特征列表必须与保存状态相同。`--chunk-mib` 默认 8，范围 1–256；`--max-bytes` 限制本次新增读取字节，不包括断点处重新读取的重叠部分。

## 状态与验证

唯一状态文件为 `scan.json`，通过临时文件、刷新及原子替换写入。它包含输入身份、特征列表、已读连续区间 `covered: [0, scanned_to]`（右端不含）、全部命中、`complete`、`status` 和错误。`runs` 另存每次调用的运行 ID、Python/系统、实际块大小、上次覆盖终点、本次覆盖区间与重叠读取起点。不会记录输入的绝对路径或调用凭据。

输入身份包括长度、修改时间、inode/设备标识，以及首尾各最多 64 KiB 的 SHA-256。这是续扫一致性检查，**不是完整镜像哈希**。输入在中间被修改且攻击者同时恢复修改时间时，首尾样本不能保证识别；对证据镜像另行保存全文件哈希，扫描期间保持只读。

每块与续扫位置均保留最长特征长度减一的重叠，命中按 `(id, offset)` 去重，也识别互相重叠的匹配。进程突然退出时，最后一次原子保存的区间可续跑；未完成的块会重新读取。`paused` 表示达到主动字节限制，返回码为 0，但 `complete` 为 false。

短读、读取错误、输入身份变化和超过 100,000 次命中都会失败，返回码为 2；有已建立状态时记录 `incomplete` 或 `input_changed`。输入变化后必须另开扫描；命中上限意味着特征选择过宽，当前块的新增命中和覆盖均不提交。不要把错误当作没有找到。

只有 `status: complete`、`complete: true` 且覆盖终点等于身份中的长度时，才表示整个镜像已完成这组精确特征搜索。命中必须继续做片段重组、格式结构及完整像素解码；没有命中也不能证明未知片段、控制器隐藏页面或已覆盖字节可恢复性。

# 恢复工具与验证库

核验日期：2026-09-15。以下是按能力选择工具的参考，不代表每款工具已在本机、每个系统或每个相机型号上实测。执行时记录实际版本、来源与功能探测结果，软件版本和许可限制可能变化。

## 工具选择

| 工具 | 许可与平台 | 适合的步骤 | 边界与获取方式 |
|---|---|---|---|
| GNU ddrescue | 开源，GPL-2.0-or-later；Linux/macOS；Windows 可使用 Cygwin 提供的 x86_64 包，WSL 仅在设备可达时使用 Linux 版 | 把整张卡读入独立介质上的镜像，记录读错范围，按 mapfile 续传 | 是读取与成像工具，不能独自修复照片。mapfile 与源设备身份必须配套，不能把未知/坏区当作已读取零值。官方源码、发行版包或已核验的包管理器。[官方主页](https://www.gnu.org/software/ddrescue/)、[手册](https://www.gnu.org/software/ddrescue/manual/ddrescue_manual.html)、[Cygwin 包](https://cygwin.com/packages/summary/ddrescue.html) |
| TestDisk | 开源，GPL-2.0-or-later；Windows/Linux/macOS | 从镜像列出并抽取仍有目录记录的 FAT/exFAT 等文件，恢复删除记录，尽可能保留原名 | 同时具备修改分区表、引导扇区和 FAT 的功能；本 skill 使用分析、列举、复制能力，修复写入只允许在镜像副本中做明确实验。官方压缩包包含 PhotoRec。[功能](https://www.cgsecurity.org/wiki/TestDisk)、[下载](https://www.cgsecurity.org/wiki/TestDisk_Download) |
| PhotoRec / QPhotoRec | 开源，GPL-2.0-or-later；Windows/Linux/macOS，WSL 可分析普通镜像 | 目录损坏、0 字节、删除或格式化后的文件雕刻；对照其他方法找漏项 | 基于文件签名，不恢复原目录和原始文件名，碎片化文件不能保证完整。可读 raw/E01 镜像；对源介质只读。[原理与支持](https://www.cgsecurity.org/wiki/PhotoRec)、[恢复手册](https://www.cgsecurity.org/testdisk_doc/photorec.html) |
| The Sleuth Kit（TSK） | 开源；主体 CPL/IPL，部分组件另有许可；Windows 和 Unix，包括 Linux/macOS | `mmls` 检查分区；`fsstat` 检查文件系统；`fls` 列目录与删除记录；`istat` 检查分配；`icat` 抽取 | 当前官方明确列出 ExFAT 支持；能从记录恢复多少取决于剩余元数据，不能凭空找回已清零的长度或首簇。下载官方二进制或源码，运行时探测 `-f list`。[支持](https://sleuthkit.org/sleuthkit/desc.php)、[fls](https://sleuthkit.org/sleuthkit/man/fls.html)、[下载](https://www.sleuthkit.org/sleuthkit/download.php)、[许可](https://sleuthkit.org/sleuthkit/licenses.php) |
| pytsk3 | Python 绑定开源，Apache-2.0；其打包的 libtsk 另有许可 | 自动枚举镜像中的文件记录、分配段和恢复证据 | 属于可选依赖；安装受 Python ABI、编译器及 libtsk 版本影响，失败时改用 TSK CLI。官方建议隔离处理不可信数据。选择 `py4n6/pytsk` 上游，不凭同名 PyPI 包假定来源。[仓库、构建与限制](https://github.com/py4n6/pytsk) |
| exfatprogs | 开源，GPL-2.0 系列，以各文件 SPDX 为准；上游主要面向 Linux，WSL 可操作镜像 | `dump.exfat`/`exfat2img` 保全元数据；`fsck.exfat -n` 对分区镜像做一致性诊断 | `exfat2img` 仅转储元数据，无法替代包含照片内容的完整镜像。修复选项会改变文件长度、断开共用簇、删除目录项；不可把“检查通过”当作照片恢复成功。macOS 的 `fsck_exfat` 是另一个实现，不混用参数。不要承诺上游原生支持 Windows/macOS。[上游](https://github.com/exfatprogs/exfatprogs)、[fsck 手册](https://github.com/exfatprogs/exfatprogs/blob/master/manpages/fsck.exfat.8) |
| DMDE | 闭源商业软件，有免费版；Windows/Linux/macOS | 作为独立文件系统重建、Raw 扫描、碎片定位及镜像抽取的交叉验证工具 | 免费版每次可恢复当前文件面板最多 4000 个文件，不等于无限目录批量恢复；付费许可另查。包含磁盘编辑能力，禁止对原卡提交修改。官方安装包，不捆入 skill。[功能](https://dmde.com/manual/about.html)、[Full Scan](https://dmde.com/manual/fullscan.html)、[免费版限制](https://dmde.com/manual/editions.html)、[平台](https://dmde.com/manual/sysrequire.html) |
| R-Studio（R-Tools Technology） | 闭源商业软件；分别提供 Windows/macOS/Linux 版 | 第二种目录重建、已知文件类型搜索与磁盘镜像分析；复杂案例的可选人工工具 | 注意区分同名的 R 语言 IDE。Demo 只能恢复小于 1024 KB 的文件，较大文件可预览，RAW 通常需要许可才能导出；预览不能证明 RAW 全部像素完整。不要让用户仅为“找到了文件头”付费。[功能与 Demo 限制](https://www.r-studio.com/data-recovery-software/)、[Linux 官方下载](https://www.r-studio.com/data_recovery_linux/Download.shtml) |

## PhotoRec 的使用细节

- 有删除记录时，同时尝试目录恢复与雕刻；两种结果按哈希、内容、元数据去重，不能用文件总数判断新增恢复数。
- 目录、位图、FAT 受损或文件记录被截短时，扫描整个相关分区；必要时检查整张镜像的分区外区域。官方手册的“仅未分配空间”支持名单未列 exFAT，不为 exFAT 编造这一选项。
- JPEG 碎片可以尝试 `bruteforce`；成本较高，仍需完整解码。保留损坏候选使用 `Keep corrupted files`，输出放入待验证区。
- 工具按块扫描仍可能漏过非对齐数据。少量漏项需要补做带块边界重叠的逐字节签名或已知片段搜索，不能把再跑一次相同参数叫作新方法。
- `t*.jpg` 是嵌入缩略图；`b*` 是损坏候选；均不能计作完整原图。原名、原始创建时间缺失时记录未知，不将 PhotoRec 生成名或从 EXIF 推出的时间冒充原始文件系统信息。

参考：[选项、扫描范围与命名](https://www.cgsecurity.org/testdisk_doc/photorec.html)。

## 验证与元数据

| 工具/库 | 安装与许可 | 可以确认 | 不能据此确认 |
|---|---|---|---|
| ExifTool | 官方 Windows 包、macOS 包或 Perl 发行版；开源，Perl Artistic/GPL 二选一 | 相机型号、序号、拍摄时间、MakerNotes、尺寸、偏移和嵌入预览；辅助同一照片匹配 | 能读 EXIF 不代表压缩像素完整。它也有写入功能，提取时不带标签赋值或覆盖参数。[安装](https://exiftool.org/install.html)、[上游与许可](https://raw.githubusercontent.com/exiftool/exiftool/master/README) |
| Pillow | Python 虚拟环境安装 `Pillow`；MIT-CMU；官方 Windows/macOS/Linux wheels 依版本和架构提供 | 识别后重新打开并 `load()`，读取完整栅格；多帧逐帧验证 | `Image.open()` 是惰性读取；`verify()` 明确不解码像素。保持 `LOAD_TRUNCATED_IMAGES=False`，不可容错后宣称完整。[Image API](https://pillow.readthedocs.io/en/stable/reference/Image.html)、[ImageFile](https://pillow.readthedocs.io/en/stable/reference/ImageFile.html)、[安装](https://pillow.readthedocs.io/en/stable/installation/index.html)、[许可](https://pillow.readthedocs.io/en/stable/about.html) |
| libjpeg-turbo / `djpeg` | 三种兼容 BSD 风格开源许可；官方 Windows/macOS/Linux 安装包 | JPEG 完整熵解码与警告检查，独立于文件头测试 | 解码器可能容忍错误，必须捕获警告、退出码和输出尺寸；同一 libjpeg 后端的两个封装不算两个独立解码实现。[官方二进制](https://libjpeg-turbo.org/Documentation/OfficialBinaries)、[程序/API 文档](https://libjpeg-turbo.org/Documentation/Documentation)、[许可](https://github.com/libjpeg-turbo/libjpeg-turbo) |
| jpeginfo | GPL-3.0；官方主要测试 Linux/macOS | `-c` 完整 JPEG 解压检查和批量状态输出 | 不宣称原生 Windows 已验证；Windows 使用 libjpeg-turbo 或在 WSL 中验证镜像导出的文件。避免 `-d` 删除模式。[上游](https://github.com/tjko/jpeginfo) |
| LibRaw / rawpy | LibRaw 为 LGPL-2.1/CDDL-1.0 二选一；rawpy 绑定 MIT，附带 LibRaw 仍有其许可；rawpy 提供主流 64 位 Windows/macOS/Linux wheels | `unpack()` 解码 RAW 像素，`postprocess()` 生成完整图像；记录相机、压缩类型、尺寸、解码错误和警告 | `extract_thumb()` 仅验证预览。相机/压缩变种不支持应标记“验证器不支持”，不能直接判定损坏。rawpy 的坏点修补功能会改变像素，不属于原始数据恢复。[rawpy 安装](https://github.com/letmaik/rawpy)、[API](https://letmaik.github.io/rawpy/api/rawpy.RawPy.html)、[LibRaw 许可](https://www.libraw.org/docs)、[错误与警告](https://www.libraw.org/docs/API-datastruct-eng.html) |

完整解码是必要条件，仍不能单独证明原始字节身份；JPEG 和很多 RAW 像素流没有端到端校验和。结合文件段边界、分配链来源、读取覆盖图、解码器诊断、完整尺寸及图像检查形成验收证据。SHA-256 证明某个候选/副本保持一致，只有存在可信原始哈希时才能证明与原件逐字节相同。

运行批量 RAW 解码时按峰值内存限制并发；超时或进程崩溃归为“验证未完成”，不能假装失败照片已经检查完。Linux rawpy/OpenMP 组合使用独立进程或 `spawn`，避免 `fork` 导致死锁；这也是上游明确列出的限制。[rawpy FAQ](https://github.com/letmaik/rawpy)。

## 有意义的进一步尝试

| 当前证据 | 下一种办法 | 完成后必须留下的结果 |
|---|---|---|
| 目录还在，长度/首簇异常 | 比较目录项、主备引导区、FAT、位图；从保全的系统修复日志逆推截断点 | 原始字段、候选簇链、来源偏移、每一步假设 |
| 目录恢复失败 | PhotoRec 与另一个独立解析器对照；整分区/整镜像扫描 | 扫描范围、已读取字节、错误范围、唯一候选与验证状态 |
| 文件头找到但完整解码失败 | 比较分配链与物理连续读取；寻找孤立链、碎片边界和已知像素流锚点 | 哪些片段命中、如何拼接、失败的准确偏移；禁止只拼文件头 |
| 局部压缩条带损坏 | 用对应格式上游解码器研究独立块/条带，尝试有证据的原始片段重组 | 全部条带验证；若只能保全部分像素，单列部分恢复 |
| 发现覆盖或不可读区域 | 查双卡、电脑导入、备份、相册原件；检查已有完整镜像/不同读取结果 | 可恢复的原始范围与确实缺失范围；不要无边界重复读取故障卡 |

软件无法从现有逻辑块中恢复已被真正覆盖的原始字节。由缩略图放大、JPG 转 RAW、生成式补图、补零、跨照片借像素得到的输出，只能作为明确标注的衍生图，不能记作原文件恢复成功。

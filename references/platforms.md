# Windows、WSL、Linux 与 macOS 操作边界

核验日期：2026-09-15。共同工作对象是保存在健康独立介质上的普通镜像文件；物理采集是各平台分别适配的一层。跨平台兼容不等于每个平台都能直通所有读卡器。

## 平台能力

| 平台 | 读取物理卡 | 镜像分析与照片验证 | 必须核实 |
|---|---|---|---|
| Windows 原生 | 管理员权限的可靠成像工具；TestDisk/PhotoRec、DMDE、R-Studio 有 Windows 版 | Python + Pillow/rawpy + ExifTool；TSK/PhotoRec 可分析镜像 | 实际 `PhysicalDrive` 与卡型号、容量、序列号的映射；盘符只代表卷，不能代替整盘身份 |
| WSL 2 | 不默认具备。`wsl --mount` 不支持 USB/flash/SD reader；USB/IP 是另一个可选通道 | 直接处理 Windows 侧创建的镜像，或复制到 Linux 文件系统；使用 Linux 工具链 | `lsusb` 出现只代表 USB 可见，还需 `lsblk` 和只读读取确认块设备；有驱动/架构差异时回到 Windows 原生成像 |
| Linux 原生 | 核对 `/dev/disk/by-id` 和 `lsblk`；卸载全部相关分区后用 GNU ddrescue 等读取 | TSK、PhotoRec、exfatprogs、Pillow/rawpy、ExifTool | 防止桌面自动挂载；不要把可变 `/dev/sdX` 名当永久身份；读卡器可能不暴露真实卡序列号 |
| macOS | 核对 `diskutil` 信息；`/dev/rdiskN` 可用于顺序读取；需要实际进程的系统隐私权限及相应设备权限 | TSK、PhotoRec、Pillow/rawpy、ExifTool；GNU ddrescue 可作采集 | 卷路径、`diskN`、分区偏移与物理卡匹配；重新插拔后重查设备号；`sudo` 与完全磁盘访问权限属于不同条件 |

来源：[CGSecurity 平台与权限](https://www.cgsecurity.org/testdisk_doc/photorec.html)、[DMDE 平台要求](https://dmde.com/manual/sysrequire.html)、[WSL 挂盘限制](https://learn.microsoft.com/en-us/windows/wsl/wsl2-mount-disk)、[WSL USB/IP](https://learn.microsoft.com/en-us/windows/wsl/connect-usb)、[Apple 文件访问保护](https://support.apple.com/en-ca/guide/security/secddd1d86a6/web)。

## 只读发现命令

下面的命令只列设备和运行环境，不挂载、不修复，也不自动选择源盘。记录容量、型号、序列号、物理盘与分区的关系；匿名或重复序列号需要更多证据区分。

Windows PowerShell：

```powershell
Get-Disk | Select-Object Number,FriendlyName,SerialNumber,UniqueId,BusType,Size,LogicalSectorSize,PhysicalSectorSize,IsReadOnly,IsOffline,OperationalStatus
Get-Partition | Select-Object DiskNumber,PartitionNumber,DriveLetter,Offset,Size,Type,AccessPaths
```

`Get-Disk` 无法显示所有类型的动态磁盘；不要将列表空缺理解为不存在。来源：[Get-Disk](https://learn.microsoft.com/en-us/powershell/module/storage/get-disk)、[Get-Partition](https://learn.microsoft.com/en-us/powershell/module/storage/get-partition?view=windowsserver2025-ps)。

Linux，或已经进入的 WSL Linux 终端：

```bash
lsblk --json --bytes --output NAME,PATH,TYPE,SIZE,MODEL,SERIAL,TRAN,RO,MOUNTPOINTS,LOG-SEC,PHY-SEC
```

旧版 util-linux 不识别列名时查看 `lsblk --help`，用该版本支持的 `MOUNTPOINT` 等列重新执行并记录能力差异。这里的 `RO` 是当前内核观察值，不等于硬件写保护的独立证明。[lsblk 手册](https://man7.org/linux/man-pages/man8/lsblk.8.html)。

macOS：

```bash
diskutil list external physical
diskutil info -all
```

`info -all` 包含内部盘信息，只在本地核对并保留必要字段。确定真实设备标识后可用 `diskutil info -plist` 加该标识获取精确属性；此处不预填设备号。参数已对照本机 `man diskutil` 的 `list`/`info` 定义，执行环境仍以自己的手册为准。

WSL 宿主 PowerShell：

```powershell
wsl --list --verbose
wsl --version
```

已安装 USBIPD 时，再运行只列清单的命令：

```powershell
usbipd list
```

WSL 内可用 `uname -r` 查看内核；已经安装 usbutils 时可用 `lsusb` 查看 USB 枚举，再结合 `lsblk` 判断是否实际暴露块设备。不要自动执行 `bind`、`attach`、`mount` 或将 USB 总线 ID 当磁盘 ID。[微软 WSL USB 文档](https://learn.microsoft.com/en-us/windows/wsl/connect-usb)。

## 连接与权限

在已经授权的恢复任务范围内推进读取、镜像分析、导出及验证；不要机械追加确认。只在设备身份不明确、用户凭据/物理操作不可代做、或下一步会改写原卡时要求解决该具体问题。

原卡保持只读，输出放到另一块物理介质。硬件写保护器更可靠；SD 卡/转接套的锁定滑块是否生效由读卡器执行，必须核实实际状态。卡片已经插入时，记录当前挂载及系统检查状态，正常卸载相关卷，保留设备用于原始读取。卸载以后重新确认未挂载，再采集。不要重复插拔以试探权限；每次插入都可能触发系统挂载流程。

操作系统挂载前可能已执行检查，事后以 `O_RDONLY` 打开设备无法撤销此前写入。不能仅凭恢复脚本“只读”声称整个事故过程没有系统写入。保全事故时间附近的系统日志；其他卡是否遭遇类似过程须各自核实。

macOS 遇到 `Operation not permitted` 时区分文件沙箱、TCC/FDA、管理员权限、设备忙和介质不可达。管理员密码不自动绕过 TCC；让实际运行终端/恢复宿主获得需要的系统设置授权，再验证只读访问。不要修改 TCC 数据库、关闭 SIP、删分区表或绕过系统保护来获得访问。[Apple 权限说明](https://support.apple.com/en-ca/guide/security/secddd1d86a6/web)、[PhotoRec 的 FDA 说明](https://www.cgsecurity.org/testdisk_doc/photorec.html)。

WSL 中 `/mnt/c`、`/mnt/d` 等 Windows 卷路径可访问现存文件，但不能因此扫描卡片未分配空间。优选 Windows 原生成像后由 WSL 分析普通镜像。确有需求才配置 USBIPD：微软文档要求符合版本的 WSL 2/内核，`bind` 需要管理员权限，设备 attach 后 Windows 暂时不能使用该 USB 设备。保持两侧没有应用占用源卡；不要把安装 USBIPD 当作必定能获得 SD 块设备的承诺。[挂盘与卷路径](https://learn.microsoft.com/en-us/windows/wsl/wsl2-mount-disk)、[USBIPD 要求](https://learn.microsoft.com/en-us/windows/wsl/connect-usb)。

## 安装与能力探测

默认不安装全部候选工具。按当前分支补足依赖，安装到健康系统盘的虚拟环境或用户工具目录。软件包不能下载到原卡。使用工具的官方页面确认名称、架构、稳定版、签名/哈希与许可，避免同名下载站。不要为了执行恢复而关闭杀毒或全局系统防护。

- 各平台使用受支持 Python，在虚拟环境中按需安装 `Pillow`、`rawpy`。无法获得匹配 wheel 时，记录缺失能力并选择官方解码器或其他平台，不无限编译。
- Windows：CGSecurity 官方压缩包；ExifTool 官方 Windows 发行包；rawpy/Pillow 官方 PyPI wheel。镜像阶段可选 DMDE/R-Studio 官方包，明确免费/试用限制。
- Linux/WSL：确认发行版与包名后安装工具，常见 Debian/Ubuntu 名称是 `gddrescue`、`testdisk`、`sleuthkit`、`exfatprogs`、`libimage-exiftool-perl`、`jpeginfo`；必须通过本机包索引检查可用性，不能把 GNU ddrescue 与 `dd_rescue` 混淆。
- macOS：已存在 Homebrew 时可查询 `ddrescue`、`testdisk`、`sleuthkit`、`exiftool`、`jpeginfo`；存在不等于当前系统/架构可装。也可使用上游二进制。不要以安装恢复工具为由移除所有 quarantine 属性。
- `pytsk3` 是可选适配器；无可用二进制时可降级 TSK CLI，不阻断其他恢复。

安装来源：[CGSecurity](https://www.cgsecurity.org/wiki/TestDisk_Download)、[rawpy](https://github.com/letmaik/rawpy)、[Pillow](https://pillow.readthedocs.io/en/stable/installation/index.html)、[ExifTool](https://exiftool.org/install.html)、[TSK](https://www.sleuthkit.org/sleuthkit/download.php)、[exfatprogs](https://github.com/exfatprogs/exfatprogs)。

能力检查应包含：工具路径及版本、Python 架构、RAW 解码器实际版本、目标相机/编码支持、源介质只读可达性、目标空闲空间、最大文件大小、目的文件系统时间精度。将这些结果写入案例报告，不能把“依赖已安装”当作可恢复证明。

## 成像与扫描规则

整盘、分区和文件内部偏移分别命名，统一采用字节作为内部单位；TSK 的 `-o` 等参数使用扇区单位时，显式记录扇区大小并换算，不能套用固定 512 字节。镜像必须覆盖需要搜索的源范围；被排除区、未读区、坏区必须有图谱。

GNU ddrescue 输出使用新建的普通镜像文件及专用 mapfile；依据已核验设备生成命令，不能在指南中给可直接误写实体磁盘的占位例子。源卡不要读写挂载；官方手册明确建议完全不挂载，并保留 mapfile 以便续传和分段读取。不要对有 I/O 错误的源介质运行文件系统修复。[ddrescue 安全使用](https://www.gnu.org/software/ddrescue/manual/ddrescue_manual.html)。

只读检查也需要核实具体实现：Linux exfatprogs 的 `fsck.exfat -n` 承诺不修复，macOS 的 `fsck_exfat` 参数以本机手册为准。对不确定工具使用镜像副本。`chkdsk /f`、`/r`、磁盘工具“急救”、`fsck -y`、格式化、写入式容量/健康测试不属于原卡恢复流程，不能顺手执行。[exfatprogs 手册](https://github.com/exfatprogs/exfatprogs/blob/master/manpages/fsck.exfat.8)。

获取稳定镜像后，所有算法在镜像上执行，减少原卡重复读取。进程退出码、完成标记、总字节数、坏区统计和输出文件实际状态需要同时核对；进度条到 100% 或后台 PID 消失均不能单独证明成功。

## 第 3 步的默认备份目录

位置选择遵循 [固定工作流](workflow.md)：已指定路径直接沿用；没有指定时提出默认目录中的新任务子目录，再接受默认或用户输入的其他路径。解析后显示实际绝对路径，不把界面上的“桌面”“下载”当作磁盘路径拼接。

Windows 用系统特殊目录 API 读取当前用户的物理桌面，兼容目录重定向，不能固定拼接用户目录加 Desktop。PowerShell 只读查询：

```powershell
[Environment]::GetFolderPath([Environment+SpecialFolder]::DesktopDirectory)
```

结果为空或不可达时报告问题并接受用户指定，不猜测替代用户路径。[DesktopDirectory 定义](https://learn.microsoft.com/en-us/dotnet/api/system.environment.specialfolder)、[GetFolderPath](https://learn.microsoft.com/en-us/dotnet/api/system.environment.getfolderpath)。

macOS 默认当前用户的下载目录，通常是 `~/Downloads`。可通过系统路径查询取得真实位置，再解析已有路径别名：

```sh
osascript -e 'POSIX path of (path to downloads folder)'
```

WSL 从 Windows 宿主查询上述桌面位置，并用 `wslpath -u` 转成当前发行版路径；清理返回的行尾 CR 后将路径作为单独参数传入，不进行 shell 文本拼接。宿主调用不可用、Windows 挂载被禁用或目标不可写时接受用户指定，不能静默改成 `~/Desktop`。

Linux 默认 `xdg-user-dir DOWNLOAD` 指定的目录，工具不可用或未返回有效目录时建议 `~/Downloads`。这是本 skill 的默认约定，用户指定路径始终覆盖默认值。[xdg-user-dir 手册](https://manpages.debian.org/trixie/xdg-user-dirs/xdg-user-dir.1.en.html)。四个平台都要核对目的介质、空间、可写性和文件名/时间支持后再创建任务子目录；读取默认位置本身不代表复制已执行。

## 原名与时间的跨平台保留

目录项仍有原名时照原名导出。仅雕刻获得的候选保留偏移式命名，元数据、配对照片和序列号仅作为有证据的匹配依据。不能靠文件顺序推算后静默冒充原名。EXIF 拍摄时间、文件系统创建时间、修改时间分别记录，来源与时区不明确的值保持未知。

同时检查目标的大小写敏感性、Unicode 名称碰撞、Windows 保留名/非法字符与路径长度。不能表示原名时选能保留它的目标文件系统；只能使用当前目标时保留原始名称到清单，生成唯一安全替代名并明确映射。不得静默改名、覆盖同名文件，或仍声称名称完全保真。

Python `shutil.copy2()` 不能保全所有元数据；`os.utime()` 只设置访问与修改时间。Windows 的 `SetFileTime` 支持创建、访问和写入时间；macOS 可使用原生 `getattrlist`/`setattrlist` 或已经验证的工具设置创建时间，并再次读回。Linux 常可读取 birth time，但没有通用可移植的创建时间设置方式，`ctime` 记录元数据变更时间；WSL 的行为还取决于 ext4/DrvFS 与 Windows 后端。

因此每个输出分别记 `creation_time_preserved` 和 `mtime_preserved`。若目标平台/文件系统无法写入原创建时间，将原值完整保存在 manifest，明确报告这个限制；不要把“元数据已记录”称为“Finder/资源管理器创建日期已保留”。比较时使用原系统/API 的整数时间值和实际精度，不强制断言所有文件系统都支持纳秒精度。

依据：[Python shutil 限制](https://docs.python.org/3/library/shutil.html)、[Python stat/utime](https://docs.python.org/3/library/os.html)、[Windows SetFileTime](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfiletime)、[Apple getattrlist](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/getattrlist.2.html)、[Apple setattrlist](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/setattrlist.2.html)。

## 兼容性验收

公共脚本只能处理普通镜像/导出文件时，明确写出这一范围；不要用普通文件读取通过来宣称实体卡采集也已通过。最低测试夹具包含中文/空格路径、零字节文件、合法 JPEG、被截尾 JPEG、正常 RAW、缺失解码依赖、相机不受支持、输出已存在、路径重叠、跨扫描块边界签名，以及已删除但未覆盖的镜像记录。

最终列出实际测试过的平台及环境；其他平台可注明“实现已适配，未在该系统实测”。Windows/WSL/Linux/macOS 全部写在支持表里，不应代替真实平台验收记录。

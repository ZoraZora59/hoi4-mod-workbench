# 钢铁雄心 IV 模组工作台

一个仓库可以维护多个独立的 Steam 创意工坊作品。每个模组的可发布内容放在 `mods/<标识>/`，有自己的 `descriptor.mod`、模组版本和工坊 ID。原版游戏文件保留在 Steam 库。设计文档、工具和测试记录放在各模组目录之外。

## 在分支里迭代《烽火将星》

克隆仓库后，在仓库根目录运行以下 PowerShell 命令即可开始修改完整版。脚本、双语文本和游戏加载的 DDS 都随 Git 提供。

```powershell
git switch -c feature/fenghuo-update
py -3.12 -X utf8 tools/hoi4.py check fenghuo_generals
```

玩法和人物到任条件见[模组说明](docs/烽火将星.md)。要改头像，先看[美术源文件和导出方法](art/fenghuo_generals/portraits/README.md)，其中包含高清画稿、参考图和裁切参数。在本机游戏中试用分支时，按下文的 `link` 步骤登记对应模组。

## 试用已登记的示例

本机装有 Steam 版 HOI4 **1.20.1.0 (724a)** 和 Paradox Launcher **2026.14**。示例叫 **[本地测试] HOI4 工作台**，已登记到本机的模组目录。它提供一个手动触发的双语事件，没有自动开局效果。

1. 从 Steam 打开游戏启动器，在“Mod 库”找到示例。新建一个开发播放集，只加入并启用该示例。
2. 开一个普通、非铁人单人新局。打开游戏控制台，输入 `event workbench_probe.1`。简中界面的预期结果是标题“工作台测试”和按钮“关闭”，切换英文后应显示“Workbench test”和“Close”。
3. 查游戏用户目录的 `logs/game.log`，事件执行时脚本会写入 `WORKBENCH_PROBE_EVENT_LOADED`。日常游玩时从启动器选回原播放集。

对本机这套环境，已用独立的启动器目录回读示例的中文名、来源 `local`、状态 `ready_to_play`、模组版本 `0.1.0` 和兼容声明 `1.20.*`。事件弹窗、两种语言的实际显示和工坊订阅端均留待客户端验收。[本机启动器验证记录](docs/launcher-probe.json)

《烽火实业》发布包位于 `mods/fenghuo_industry/`，企业、内迁和开局彩蛋见[模组说明](docs/烽火实业.md)。

《烽火寰宇》位于 `mods/fenghuo_world/`，中国统一后的扩张国策和区域整合见[模组说明](docs/烽火寰宇.md)。

## 创建正式模组

在此目录打开 PowerShell。工具使用 Python 3.12 或更新版的 Windows 标准库。下面用 `industry_notes` 演示，实际制作时换成作品自己的标识和名称。

```powershell
py -3.12 -X utf8 tools/hoi4.py doctor
py -3.12 -X utf8 tools/hoi4.py new industry_notes "工业纪事" --tag Events
py -3.12 -X utf8 tools/hoi4.py editor industry_notes
code ".local/industry_notes.code-workspace"
```

`new` 仅创建该作品的基础描述文件。可根据设计在其目录中新增 `events/`、`common/decisions/`、`common/national_focus/`、`localisation/` 或 `gfx/`。第一次制作建议先完成一个能在正常游玩流程中触发的选择，再扩展内容。

```powershell
py -3.12 -X utf8 tools/hoi4.py check industry_notes
py -3.12 -X utf8 tools/hoi4.py link industry_notes
```

`check` 检查描述文件的关键字段、项目间的工坊 ID 冲突，以及本地化文件的 UTF-8 BOM 和语言头。游戏脚本的作用域和实际效果还要结合原版文档与游戏验证。

`link` 在游戏用户目录的 `mod/` 下生成外部描述文件与同名 NTFS 目录联接。游戏和启动器从这个短标识目录读取 E 盘源码。改脚本或美术后直接重开游戏测试即可；改名称、版本、标签或依赖后重新执行 `link` 同步外部描述。若工坊 ID 与已有登记不一致，工具会保留原记录并提示核对。

第二个作品换用另一标识，重复上述步骤。每个作品使用自己的编辑器工作区和开发播放集。查看示例时可以直接打开 [示例编辑器工作区](.local/workbench_probe.code-workspace)。在另一台电脑上运行 `editor` 和 `link` 可重新生成本机文件。

## 查询脚本用法

在项目目录运行 `lookup` 可查看当前安装版本随附的文档原文、作用域或修正分类，以及最多三个不同原版文件中的用例。文件路径相对于输出中的游戏目录，行号从 1 开始。

```powershell
py -3.12 -X utf8 tools/hoi4.py lookup add_timed_idea
py -3.12 -X utf8 tools/hoi4.py lookup production_speed_arms_factory_factor
py -3.12 -X utf8 tools/hoi4.py lookup resistance_target --json
```

查询覆盖效果、触发器和修正。同名条目分别列出，具体修正名会与文档列出的适用类型核对。用例来自游戏及 DLC 的 `events/`、`common/` 和 `history/` 散装文本脚本，不含压缩包。名称只在原版脚本中出现时，仍可查看用例。`--json` 分别返回文档条目 `entries` 和脚本用例 `examples`。两者都为空时，命令返回退出码 1，并尽可能给出拼写建议。

## 对比测试日志

以 `workbench_probe` 为例。每个模组独立保存对照，正式制作时把命令中的标识换成自己的模组目录名。

1. 做一次对照运行。要看启用模组带来的变化，就先停用目标模组，保持游戏版本、DLC、其他模组、语言和测试步骤一致。要看一次代码修改的影响，也可以用修改前的已知版本作对照。
2. 退出游戏后、再次启动前，保存当前的对照日志。

   ```powershell
   py -3.12 -X utf8 tools/hoi4.py logs baseline workbench_probe
   ```

3. 启用目标模组，用相同条件测试并退出。在下一次启动游戏前运行以下命令。后续测试可以反复与这一份对照比较。

   ```powershell
   py -3.12 -X utf8 tools/hoi4.py logs diff workbench_probe
   ```

报告按 `error.log` 和 `text.log` 分别比较，忽略记录头中的墙钟时间与游戏日期。原来出现 2 次、本轮出现 5 次的同一条诊断会显示 `+3`，附第一条超出对照次数的记录原文和日志行号。若原文包含项目中的文件路径，报告会列出匹配路径；来源不明确的新增项也会显示。游戏、DLC、其他模组和测试步骤都可能影响差异，路径匹配仅用于定位。

对照快照在 `.local/logs/<模组标识>/baseline.json`，包含采集时间、当时的游戏版本、启动器配置和日志原文。游戏更新或测试条件改变后，可用 `logs baseline <模组标识> --replace` 保存新对照。报告会提示两次日志时间和内容均未变化、实际游戏构建不同、DLC 配置不同等情况。启动器配置取自采集时的 `dlc_load.json`。

自动化可读取 `logs diff <模组标识> --json`。退出码 `0` 表示没有新增诊断，`1` 表示有新增，`2` 表示比较失败或不完整。例如本轮缺少对照中有的 `text.log` 时，报告仍列出 `error.log` 的差异，并标记 `complete: false`。

## 开发资料

| 要做的事 | 从这里开始 |
| --- | --- |
| 从确认改动走到实机验收、发布及环境恢复 | [迭代 SOP](docs/模组设计与调试.md#迭代-sop) |
| 从玩法构想确定脚本、AI 行为和验收条件 | [模组设计与调试](docs/模组设计与调试.md)，含一个可量化的瑞典工业决议设计案例 |
| 设置语法提示、查看国策树与事件树、处理新版指令误报 | [编辑器配置](docs/编辑器.md) |
| 准备封面、首次发布、更新原条目、从订阅端复测 | [创意工坊发布指南](docs/创意工坊发布.md) |
| 核对本机补丁的 trigger、effect、modifier、控制台命令 | `doctor` 输出的游戏目录下的 `documentation/`，并对照 `common/`、`events/` 中的同类对象 |

在这台电脑，Steam 游戏位于 `E:\SteamLibrary\steamapps\common\Hearts of Iron IV`。工具通过 Steam 库清单寻找 App ID `394360`，根据启动器的 `gameDataPath` 和 Windows 实际“文档”位置定位本地模组。特殊安装可在当前终端将 `HOI4_GAME_DIR` 指向游戏安装目录，将 `HOI4_USER_DIR` 指向游戏用户目录。这两个变量只供工作台脚本使用。

本仓库采用 UTF-8。新建普通脚本使用 UTF-8 无 BOM，英文和简中本地化的 `.yml` 均使用 UTF-8 带 BOM。Git 仓库在本机管理开发历史；正式发布通过 HOI4 启动器提交单个模组目录。[Paradox 官方制作与上传演示](https://www.youtube.com/watch?v=E7zIU3L2eUs) · [HOI4 创意工坊](https://steamcommunity.com/app/394360/workshop/)

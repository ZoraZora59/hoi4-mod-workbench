# 《烽火将星》肖像工作文件

[masters](masters/) 保存 35 名具名人物的原始分辨率无损 WebP。林彪和李云龙各自使用完整的独立原画；五名新彩蛋人物由原始合图拆出，各自保留整个人物格的有效像素。文件名沿用游戏纹理的主干，例如陈赓为 `chen_geng`，李云龙为 `lin_zhengshan`。可用支持 WebP 的绘图软件编辑，保存母稿时选择无损编码。

[references](references/) 保存 29 名历史人物使用的面部参考、李幼斌版《亮剑》的参考帧及裁图。王近山和赵尚志另有 `-support.jpg` 辅助图。五名原创彩蛋人物的设定和合图布局见[当时使用的绘制提示词](prompts.md)。参考材料的出版者、影像性质和链接见[逐人来源清单](../../../docs/烽火将星头像来源.md)。

## 从母稿导出游戏头像

在仓库根目录执行。首次安装工具依赖时，建议放进本仓库的虚拟环境。固定 Pillow 版本以复现本版的 DXT5 编码。

```powershell
py -3.12 -m venv .local/portrait-env
& ./.local/portrait-env/Scripts/python.exe -m pip install -r art/fenghuo_generals/portraits/requirements.txt
& ./.local/portrait-env/Scripts/python.exe tools/hoi4_portraits.py --check
```

以陈赓为例，改好 `masters/chen_geng.webp` 后，可先导出至临时目录。满意后再导出至模组目录，并复核全部人物。

```powershell
$portraitPython = './.local/portrait-env/Scripts/python.exe'
& $portraitPython tools/hoi4_portraits.py --output .local/portrait-preview chen_geng
& $portraitPython tools/hoi4_portraits.py --output mods/fenghuo_generals/gfx/leaders/fhj chen_geng
& $portraitPython tools/hoi4_portraits.py --check
```

游戏使用 [156×210 的将领大图和 65×67 的任命栏小图](../../../mods/fenghuo_generals/gfx/leaders/fhj/)。具名军官的小图带透明相框和职务纸卡，纸卡上的职务符号由游戏叠加。军官获得新的顾问职务时仍使用同一张小图。两位科学家在清单中标为 `scientist`，使用研究界面的平裁小图。

如需调整取景，编辑 [crops.json](crops.json)。`large_center` 和 `small_center` 分别控制从母稿裁切时水平、垂直方向的位置，取值从 0 到 1。`small_from_large` 使用未压缩大图的像素坐标，顺序为左、上、右、下。

提交头像修改时，一起提交母稿、改动过的裁切参数和游戏目录内的成对 DDS。新增具名人物还需要注册大小图的 GFX、在人物脚本或招募效果中绑定，并更新来源清单。[GFX 注册目录](../../../mods/fenghuo_generals/interface/) · [模组人物脚本](../../../mods/fenghuo_generals/common/)

## 修改通用头像和封面

[12 人通用头像合图](legacy/generic-officers-atlas.png)按四列三行排列。前两行依次为 `male_01` 至 `male_08`，最后一行为 `female_01` 至 `female_04`。两个模组各有一份通用 DDS；修改合图后，将结果导出到两个游戏目录。可在命令末尾附加人物主干，只处理选中的格子。

```powershell
& $portraitPython tools/hoi4_portraits.py --generic --output mods/fenghuo_generals/gfx/leaders/fhj_portraits
& $portraitPython tools/hoi4_portraits.py --generic --output mods/fenghuo_portraits/gfx/leaders/fhj_portraits
& $portraitPython tools/hoi4_portraits.py --generic --check
```

独立肖像包的[高清封面](legacy/portrait-pack-cover.png)可直接编辑，使用 `--portrait-pack-cover --output mods/fenghuo_portraits` 导出，再用 `--portrait-pack-cover --check` 核对。原始绘图提示词和格子坐标见[合图与封面记录](legacy/sources.json)。

主模组的[1024 像素封面画布](legacy/main-pack-cover-reconstructed.png)由[三个历史版本的人物图层](legacy/full-cover-layers/)和文字组成。可以直接编辑画布，也可以修改[合成脚本](legacy/full-cover.py)调整文字和布局。原设计使用 Windows 的华文中宋与微软雅黑粗体，脚本支持用 `--font-dir` 指定字体目录。以下命令输出到预览目录。

```powershell
& $portraitPython art/fenghuo_generals/portraits/legacy/full-cover.py --canvas .local/cover-1024.png --preview .local/cover-512.png
```

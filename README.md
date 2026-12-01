<div align="center">

# 🦖 奶龙大笑桌宠 (Nailong Pet)

**把《杀戮尖塔 2》奶龙大笑模组搬到 Windows 桌面上！**  
在任意窗口按下你设定的全局组合键，即可随时触发奶龙大笑动画与魔性音效。

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?style=flat-square&logo=windows)](https://github.com/Carl-debug2025/nailong-pet/releases)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![PyQt5](https://img.shields.io/badge/GUI-PyQt5-41CD52?style=flat-square&logo=qt&logoColor=white)](https://pypi.org/project/PyQt5/)
[![Release](https://img.shields.io/github/v/release/Carl-debug2025/nailong-pet?style=flat-square&color=orange)](https://github.com/Carl-debug2025/nailong-pet/releases)

</div>

---

## ✨ 效果展示

<div align="center">
  <img src="docs/demo.gif" alt="奶龙大笑桌宠动画效果" width="260" />
</div>

### 设置面板（常规与快捷键 / 外观与交互 / 语调与速度）

<div align="center">
  <img src="docs/settings_overview.png" alt="设置面板预览" width="100%" />
</div>

---

## 🚀 快速开始

### 方式一：直接下载免安装 EXE（推荐）

前往 [Releases 页面](https://github.com/Carl-debug2025/nailong-pet/releases) 下载最新版的 **`奶龙大笑桌宠.exe`**，**无需安装 Python 或任何运行库**，双击即可运行。

### 方式二：源码运行

```bash
git clone https://github.com/Carl-debug2025/nailong-pet.git
cd nailong-pet
pip install -r requirements.txt

# 终端运行
python pet.py

# 或在 Windows 上双击无黑框启动
start_silent.vbs
```

### 自行打包单文件 EXE

```bat
build_exe.bat
```

打包产物位于 `dist/奶龙大笑桌宠.exe`。

---

## 🎯 核心功能

- **全局自定义组合键**：基于 Windows 原生 `RegisterHotKey`，无需管理员权限，默认 `Ctrl + Alt + C`，支持可视化一键录制任意组合键（实时冲突检测）。
- **独立语调与速度控制**：
  - 播放速度 `0.50x ~ 2.00x`（动画帧率与笑声严格音画同步）。
  - 声音语调 `-12 ~ +12` 半音（内置纯 NumPy WSOLA 变调算法，独立变调不变速，不依赖外部 FFmpeg）。
  - 内置 **原声 / 高音奶龙 / 低音炮 / 鬼畜加速** 快捷预设、**随机变声盲盒** 与 **实时试听**。
- **外观与防误触体验**：
  - `25% ~ 300%` 模型大小缩放（设置拖动实时预览、右键快捷尺寸、鼠标滚轮微调）。
  - **待机透明度调节**（待机半透明不挡视线，大笑自动恢复 100% 不透明）。
  - **鼠标穿透**（写代码/看剧/打游戏防误触）、**锁定位置与大小**、**水平镜像翻转**、**屏幕贴边吸附**。
- **原模组彩蛋与贴心细节**：
  - 大笑期间托盘图标随机切换原模组 4 张奶龙表情头像，结束后恢复。
  - 提前打断大笑时可选播放原模组 `dead` 彩蛋音效。
  - 支持 **开机自动启动**、**自动循环大笑**、**平时隐藏（召唤模式）** 及 **单实例防多开**。
- **轻量低内存占用**：
  - 474 帧动画打包为 `mmap` 逐帧 WebP 帧包（仅 2.81 MB），内存中始终只解码当前 1 帧（约 0.35 MB）；变声引擎延迟加载。
  - Windows 11 实测主进程物理内存约 **69.7 MB**，私有内存约 **27.3 MB**。

---

## 🖱️ 基础操作速查

| 操作 | 效果 |
| --- | --- |
| **`Ctrl + Alt + C`**（可自定义） | 全局触发 / 停止奶龙大笑 |
| **左键按住拖动** | 移动奶龙位置，松手自动记忆并支持贴边吸附 |
| **左键双击奶龙** | 直接触发 / 停止大笑 |
| **鼠标滚轮上下滚动** | 微调模型大小（每次 ±5%） |
| **右键奶龙 / 托盘图标** | 打开功能菜单与设置面板 |

更详细的功能说明与常见问题排查请参阅 [使用说明书.md](使用说明书.md)。

---

## 🙏 致谢与声明

- **特别感谢原作者 [@Schurfroggy](https://github.com/Schurfroggy)** 创作并开源了《杀戮尖塔 2》奶龙大笑模组：**[Schurfroggy/sts2-nndx](https://github.com/Schurfroggy/sts2-nndx)**！
- 本项目所使用的奶龙大笑透明动画帧、大笑音效、打断彩蛋音效及 4 张表情头像素材均源自上述原模组，仅做了 Windows 桌面宠物化封装与交互增强。
- 本项目仅供个人娱乐与学习交流使用，素材版权归原模组作者及相关权利方所有；如原作者认为有任何不妥之处，请随时联系，我将第一时间配合处理。

# AyachiNeneDeskPet

**绫地宁宁桌宠**是一个使用 .NET 8 和 WPF 开发的 Windows 透明桌面宠物程序，默认角色为 **AyachiNene（绫地宁宁）**。

当前版本为 **V0.2**。项目保持轻量，不依赖大型桌面 UI 框架。

## 功能

### V0.1 基础功能

- 透明无边框桌宠窗口
- 绫地宁宁 PNG 显示
- 始终置顶
- 鼠标拖拽
- 保存并恢复桌宠位置
- 角色右键菜单退出
- 多显示器基本可见区域限制
- 主窗口不显示在任务栏中

### V0.2 新增功能

- Windows 系统托盘图标
- 通过托盘显示或隐藏桌宠
- 双击托盘图标显示桌宠
- 暂停及恢复桌宠状态
- Win32 原生点击穿透
- 使用 `Ctrl + Alt + P` 切换点击穿透
- 自动、50%、75%、100%、125%、150% 等比缩放
- 缩放或显示器变化后自动校正桌宠位置
- JSON 设置持久化及损坏配置回退
- 单实例运行，重复启动时显示已有桌宠
- 退出时释放托盘图标、全局快捷键和单实例资源

当前版本没有实现动画、气泡、AI 聊天、好感度或番茄钟。

## 运行环境

- Windows 10 或 Windows 11
- [.NET 8 SDK](https://dotnet.microsoft.com/download/dotnet/8.0)

项目目标框架为 `net8.0-windows`，因此不能在 Linux 或 macOS 上直接运行。

## 构建和运行

在项目目录打开 PowerShell：

```powershell
dotnet restore
dotnet build
dotnet run --project .\AyachiNeneDeskPet.csproj
```

Release 构建：

```powershell
dotnet build .\AyachiNeneDeskPet.csproj --configuration Release
```

生成文件位于：

```text
bin\Release\net8.0-windows\
```

### Visual Studio Code

项目已经包含可提交的 VS Code 工作区配置：

- 安装工作区推荐的官方 **C# Dev Kit** 和 **C#** 扩展。
- 按 `Ctrl + Shift + B` 执行默认 Debug 构建。
- 按 `F5` 选择“C#: 调试绫地宁宁桌宠”启动调试。
- 如果桌宠已经在运行，可以选择“C#: 附加到运行中的桌宠”并选中 `AyachiNeneDeskPet.exe`。
- 可通过“终端 → 运行任务”执行 Release 构建或清理任务。

开始新的调试会话前，请先通过托盘退出已有桌宠，否则单实例服务会让新启动的调试进程直接退出。

## 使用方法

### 系统托盘

运行后，Windows 系统托盘中会出现“绫地宁宁桌宠”图标。右键图标可以：

- 显示绫地宁宁
- 隐藏绫地宁宁
- 暂停桌宠
- 恢复桌宠
- 开启点击穿透
- 关闭点击穿透
- 修改角色缩放
- 恢复默认位置
- 退出绫地宁宁桌宠

双击托盘图标也可以显示桌宠。如果保存的位置已经不在当前屏幕范围内，程序会将桌宠移动回可见区域。

### 点击穿透

开启点击穿透后，鼠标操作会传递给桌宠下方的窗口，此时不能直接拖拽角色。

使用以下全局快捷键可以随时切换点击穿透：

```text
Ctrl + Alt + P
```

也可以通过托盘菜单关闭点击穿透。如果快捷键注册失败，程序会提示错误并写入日志。

### 角色缩放

托盘菜单的“角色缩放”支持：

- 自动缩放
- 50%
- 75%
- 100%
- 125%
- 150%

缩放始终保持角色图片原始比例。缩放后如果角色超出屏幕，程序会自动校正位置。

## 设置文件

设置保存在：

```text
%LocalAppData%\AyachiNeneDeskPet\settings.json
```

示例：

```json
{
  "IsVisible": true,
  "IsPaused": false,
  "ClickThrough": false,
  "Scale": "Auto",
  "Left": 1486,
  "Top": 434
}
```

如果配置文件损坏或包含无效值，程序会使用默认设置。V0.2 也会兼容读取旧版本位于 `%LocalAppData%\DesktopPet\settings.json` 的位置设置。

错误日志位于：

```text
%LocalAppData%\AyachiNeneDeskPet\app.log
```

## 项目结构

```text
AyachiNeneDeskPet/
├─ Assets/
│  ├─ Characters/Default/idle.png
│  └─ Icons/
│     ├─ app.png
│     └─ app.ico
├─ Models/
│  └─ PetSettings.cs
├─ Services/
│  ├─ AppLogService.cs
│  ├─ CharacterAssetService.cs
│  ├─ GlobalHotkeyService.cs
│  ├─ SettingsService.cs
│  ├─ SingleInstanceService.cs
│  ├─ TrayService.cs
│  ├─ WindowInteropService.cs
│  └─ WindowPlacementService.cs
├─ Views/
│  ├─ MainWindow.xaml
│  └─ MainWindow.xaml.cs
├─ App.xaml
├─ App.xaml.cs
├─ app.manifest
└─ AyachiNeneDeskPet.csproj
```

## 技术说明

- 桌宠界面使用 WPF。
- 托盘图标使用 .NET Windows Desktop 自带的 `System.Windows.Forms.NotifyIcon`，没有额外 NuGet 依赖。
- 点击穿透使用 Win32 扩展窗口样式 `WS_EX_TRANSPARENT`。
- 全局快捷键使用 Win32 `RegisterHotKey` 和 `UnregisterHotKey`。
- 单实例使用命名互斥量，并通过命名管道通知现有实例。
- 设置文件通过临时文件替换方式保存，降低写入中断导致配置损坏的风险。

## 提交前检查

```powershell
dotnet build
dotnet format --verify-no-changes --no-restore
```

建议在 Windows 上手动验证托盘、点击穿透、多显示器和单实例行为后再发布 Release。

## 资源说明

角色名称和图片资源的相关权利归各自权利人所有。本项目仅用于学习和技术交流；公开分发或发布前，请自行确认拥有相应资源的使用与再分发权限。

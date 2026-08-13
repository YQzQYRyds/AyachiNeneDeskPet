using System.Drawing;
using System.IO;
using System.Windows.Forms;
using AyachiNeneDeskPet.Models;

namespace AyachiNeneDeskPet.Services;

public sealed class TrayService : IDisposable
{
    private readonly ToolStripMenuItem _disableClickThroughItem;
    private readonly ToolStripMenuItem _enableClickThroughItem;
    private readonly ToolStripMenuItem _hideItem;
    private readonly Icon _icon;
    private readonly NotifyIcon _notifyIcon;
    private readonly ToolStripMenuItem _pauseItem;
    private readonly ToolStripMenuItem _resumeItem;
    private readonly Dictionary<string, ToolStripMenuItem> _scaleItems = [];
    private readonly ToolStripMenuItem _showItem;
    private bool _isDisposed;

    public TrayService(string iconPath)
    {
        if (!File.Exists(iconPath))
        {
            throw new FileNotFoundException("找不到系统托盘图标。", iconPath);
        }

        _icon = new Icon(iconPath);
        ContextMenuStrip menu = new();

        _showItem = AddMenuItem(
            menu,
            "显示绫地宁宁",
            (_, _) => ShowRequested?.Invoke(this, EventArgs.Empty));
        _hideItem = AddMenuItem(
            menu,
            "隐藏绫地宁宁",
            (_, _) => HideRequested?.Invoke(this, EventArgs.Empty));
        menu.Items.Add(new ToolStripSeparator());
        _pauseItem = AddMenuItem(
            menu,
            "暂停桌宠",
            (_, _) => PauseRequested?.Invoke(this, EventArgs.Empty));
        _resumeItem = AddMenuItem(
            menu,
            "恢复桌宠",
            (_, _) => ResumeRequested?.Invoke(this, EventArgs.Empty));
        menu.Items.Add(new ToolStripSeparator());
        _enableClickThroughItem = AddMenuItem(
            menu,
            "开启点击穿透",
            (_, _) => EnableClickThroughRequested?.Invoke(this, EventArgs.Empty));
        _disableClickThroughItem = AddMenuItem(
            menu,
            "关闭点击穿透",
            (_, _) => DisableClickThroughRequested?.Invoke(this, EventArgs.Empty));

        ToolStripMenuItem scaleMenu = new("角色缩放");
        foreach (string scale in PetScaleOptions.All)
        {
            ToolStripMenuItem scaleItem = new(PetScaleOptions.GetDisplayName(scale))
            {
                Tag = scale
            };
            scaleItem.Click += (_, _) => ScaleRequested?.Invoke(this, scale);
            scaleMenu.DropDownItems.Add(scaleItem);
            _scaleItems.Add(scale, scaleItem);
        }

        menu.Items.Add(scaleMenu);
        menu.Items.Add(new ToolStripSeparator());
        AddMenuItem(
            menu,
            "设置",
            (_, _) => SettingsRequested?.Invoke(this, EventArgs.Empty));
        menu.Items.Add(new ToolStripSeparator());
        AddMenuItem(
            menu,
            "恢复默认位置",
            (_, _) => RestoreDefaultPositionRequested?.Invoke(this, EventArgs.Empty));
        menu.Items.Add(new ToolStripSeparator());
        AddMenuItem(
            menu,
            "退出绫地宁宁桌宠",
            (_, _) => ExitRequested?.Invoke(this, EventArgs.Empty));

        _notifyIcon = new NotifyIcon
        {
            Icon = _icon,
            Text = "绫地宁宁桌宠",
            ContextMenuStrip = menu,
            Visible = true
        };
        _notifyIcon.DoubleClick += NotifyIcon_DoubleClick;
    }

    public event EventHandler? ShowRequested;

    public event EventHandler? HideRequested;

    public event EventHandler? PauseRequested;

    public event EventHandler? ResumeRequested;

    public event EventHandler? EnableClickThroughRequested;

    public event EventHandler? DisableClickThroughRequested;

    public event EventHandler? RestoreDefaultPositionRequested;

    public event EventHandler<string>? ScaleRequested;

    public event EventHandler? SettingsRequested;

    public event EventHandler? ExitRequested;

    public void UpdateState(
        bool isVisible,
        bool isPaused,
        bool isClickThrough,
        string scale)
    {
        _showItem.Enabled = !isVisible;
        _hideItem.Enabled = isVisible;
        _pauseItem.Enabled = !isPaused;
        _resumeItem.Enabled = isPaused;
        _enableClickThroughItem.Enabled = !isClickThrough;
        _disableClickThroughItem.Enabled = isClickThrough;

        foreach ((string option, ToolStripMenuItem item) in _scaleItems)
        {
            item.Checked = string.Equals(option, scale, StringComparison.Ordinal);
        }
    }

    public void Dispose()
    {
        if (_isDisposed)
        {
            return;
        }

        _isDisposed = true;
        _notifyIcon.Visible = false;
        _notifyIcon.DoubleClick -= NotifyIcon_DoubleClick;
        _notifyIcon.ContextMenuStrip?.Dispose();
        _notifyIcon.Dispose();
        _icon.Dispose();
        GC.SuppressFinalize(this);
    }

    private static ToolStripMenuItem AddMenuItem(
        ContextMenuStrip menu,
        string text,
        EventHandler clickHandler)
    {
        ToolStripMenuItem item = new(text);
        item.Click += clickHandler;
        menu.Items.Add(item);
        return item;
    }

    private void NotifyIcon_DoubleClick(object? sender, EventArgs e)
    {
        ShowRequested?.Invoke(this, EventArgs.Empty);
    }
}

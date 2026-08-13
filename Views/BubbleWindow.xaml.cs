using System.Windows;
using System.Windows.Threading;
using AyachiNeneDeskPet.Models;
using AyachiNeneDeskPet.Services;

namespace AyachiNeneDeskPet.Views;

public partial class BubbleWindow : Window, IDisposable
{
    private static readonly TimeSpan DefaultDuration = TimeSpan.FromSeconds(3.2);
    private const double ScreenMargin = 8;

    private readonly CharacterConfig _characterConfig;
    private readonly AppLogService _logService;
    private readonly DispatcherTimer _hideTimer;
    private readonly WindowInteropService _windowInteropService;
    private bool _isDisposed;

    public BubbleWindow(
        CharacterConfig characterConfig,
        WindowInteropService windowInteropService,
        AppLogService logService)
    {
        _characterConfig = characterConfig;
        _windowInteropService = windowInteropService;
        _logService = logService;
        InitializeComponent();

        _hideTimer = new DispatcherTimer(
            DispatcherPriority.Normal,
            Dispatcher)
        {
            Interval = DefaultDuration
        };
        _hideTimer.Tick += HideTimer_Tick;
        SourceInitialized += BubbleWindow_SourceInitialized;
    }

    public void ShowMessage(
        string text,
        double petLeft,
        double petTop,
        double petWidth)
    {
        Dispatcher.VerifyAccess();
        if (_isDisposed || string.IsNullOrWhiteSpace(text))
        {
            return;
        }

        _hideTimer.Stop();
        MessageText.Text = text.Trim();

        if (!IsVisible)
        {
            Show();
        }

        UpdateLayout();
        UpdatePosition(petLeft, petTop, petWidth);
        _hideTimer.Start();
    }

    public void UpdatePosition(double petLeft, double petTop, double petWidth)
    {
        Dispatcher.VerifyAccess();
        if (_isDisposed || !IsVisible)
        {
            return;
        }

        double bubbleWidth = Math.Max(1, ActualWidth);
        double bubbleHeight = Math.Max(1, ActualHeight);
        double desiredLeft =
            petLeft
            + ((petWidth - bubbleWidth) / 2)
            + _characterConfig.BubbleOffsetX;
        double desiredTop =
            petTop
            + _characterConfig.BubbleOffsetY
            - bubbleHeight;

        Rect desktop = new(
            SystemParameters.VirtualScreenLeft,
            SystemParameters.VirtualScreenTop,
            SystemParameters.VirtualScreenWidth,
            SystemParameters.VirtualScreenHeight);

        Left = Math.Clamp(
            desiredLeft,
            desktop.Left + ScreenMargin,
            Math.Max(
                desktop.Left + ScreenMargin,
                desktop.Right - bubbleWidth - ScreenMargin));
        Top = Math.Clamp(
            desiredTop,
            desktop.Top + ScreenMargin,
            Math.Max(
                desktop.Top + ScreenMargin,
                desktop.Bottom - bubbleHeight - ScreenMargin));
    }

    public void HideBubble()
    {
        Dispatcher.VerifyAccess();
        _hideTimer.Stop();
        if (IsVisible)
        {
            Hide();
        }
    }

    public void Dispose()
    {
        if (_isDisposed)
        {
            return;
        }

        Dispatcher.VerifyAccess();
        _isDisposed = true;
        _hideTimer.Stop();
        _hideTimer.Tick -= HideTimer_Tick;
        SourceInitialized -= BubbleWindow_SourceInitialized;
        Close();
        GC.SuppressFinalize(this);
    }

    private void BubbleWindow_SourceInitialized(object? sender, EventArgs e)
    {
        if (!_windowInteropService.TryConfigureNonActivatingToolWindow(
                this,
                out string? errorMessage))
        {
            _logService.Warning($"气泡窗口无焦点样式设置失败：{errorMessage}");
        }

        if (!_windowInteropService.TrySetClickThrough(
                this,
                true,
                out errorMessage))
        {
            _logService.Warning($"气泡窗口点击穿透设置失败：{errorMessage}");
        }
    }

    private void HideTimer_Tick(object? sender, EventArgs e)
    {
        HideBubble();
    }
}

using System.Windows;
using System.Windows.Input;
using System.Windows.Threading;
using AyachiNeneDeskPet.Models;
using WpfKeyEventArgs = System.Windows.Input.KeyEventArgs;
using WpfMouseButtonEventArgs = System.Windows.Input.MouseButtonEventArgs;
using WpfBrushes = System.Windows.Media.Brushes;
using WpfMessageBox = System.Windows.MessageBox;

namespace AyachiNeneDeskPet.Views;

public partial class SettingsWindow : Window
{
    private static readonly TimeSpan ReleaseSettleDelay =
        TimeSpan.FromMilliseconds(220);

    private readonly DispatcherTimer _releaseTimer;
    private readonly HashSet<Key> _pressedKeys = [];
    private readonly List<Key> _pressedKeyOrder = [];
    private readonly List<Key> _lastObservedKeys = [];
    private string _selectedHotkey;
    private bool _candidateAvailable;
    private bool _isCapturing;

    public SettingsWindow(string currentHotkey)
    {
        InitializeComponent();

        _releaseTimer = new DispatcherTimer
        {
            Interval = ReleaseSettleDelay
        };
        _releaseTimer.Tick += ReleaseTimer_Tick;

        _selectedHotkey = HotkeyOptions.Normalize(currentHotkey);
        _candidateAvailable = true;
        HotkeyTextBox.Text = HotkeyOptions.GetDisplayName(_selectedHotkey);
        SaveButton.IsEnabled = true;
    }

    public Func<string, string?>? ApplyHotkeyRequested { get; set; }

    public Func<string, string?>? ValidateHotkeyRequested { get; set; }

    protected override void OnClosed(EventArgs e)
    {
        StopCapture();
        _releaseTimer.Tick -= ReleaseTimer_Tick;
        base.OnClosed(e);
    }

    private void HotkeyTextBox_PreviewMouseLeftButtonDown(
        object sender,
        WpfMouseButtonEventArgs e)
    {
        BeginCapture();
        e.Handled = true;
    }

    private void HotkeyTextBox_PreviewKeyDown(object sender, WpfKeyEventArgs e)
    {
        if (!_isCapturing)
        {
            BeginCapture();
        }

        Key key = GetEventKey(e);
        if (key == Key.Escape && _pressedKeys.Count == 0)
        {
            SetNoHotkey("快捷键已关闭。", isError: false);
            e.Handled = true;
            return;
        }

        if (key == Key.None)
        {
            e.Handled = true;
            return;
        }

        _releaseTimer.Stop();
        if (_pressedKeys.Count == 0)
        {
            _lastObservedKeys.Clear();
        }

        if (_pressedKeys.Add(key))
        {
            _pressedKeyOrder.Add(key);
        }

        _lastObservedKeys.Clear();
        _lastObservedKeys.AddRange(_pressedKeyOrder);
        ShowListeningState();
        e.Handled = true;
    }

    private void HotkeyTextBox_PreviewKeyUp(object sender, WpfKeyEventArgs e)
    {
        if (!_isCapturing)
        {
            return;
        }

        Key key = GetEventKey(e);
        if (!_pressedKeys.Remove(key))
        {
            e.Handled = true;
            return;
        }

        _pressedKeyOrder.Remove(key);
        if (_pressedKeys.Count > 0)
        {
            HotkeyTextBox.Text = HotkeyOptions.FormatPressed(_pressedKeyOrder);
            SetHint(
                $"仍在监听：{HotkeyOptions.FormatPressed(_pressedKeyOrder)}",
                isError: false);
        }
        else
        {
            HotkeyTextBox.Text = HotkeyOptions.FormatPressed(_lastObservedKeys);
            SetHint("按键已松开，正在确认快捷键…", isError: false);
            _releaseTimer.Stop();
            _releaseTimer.Start();
        }

        e.Handled = true;
    }

    private void HotkeyTextBox_LostKeyboardFocus(
        object sender,
        KeyboardFocusChangedEventArgs e)
    {
        if (_isCapturing)
        {
            StopCapture();
        }
    }

    private void ReleaseTimer_Tick(object? sender, EventArgs e)
    {
        _releaseTimer.Stop();
        if (!_isCapturing || _pressedKeys.Count > 0)
        {
            return;
        }

        List<Key> observedKeys = new(_lastObservedKeys);
        _lastObservedKeys.Clear();
        _pressedKeyOrder.Clear();
        _isCapturing = false;

        if (observedKeys.Count == 0)
        {
            SetUnavailable(
                "",
                "没有检测到快捷键，请重新按下组合键。",
                keepHotkey: false);
            return;
        }

        string display = HotkeyOptions.FormatPressed(observedKeys);
        if (!HotkeyOptions.TryCreate(
                observedKeys,
                out HotkeyBinding binding,
                out string? formatError))
        {
            SetUnavailable(
                display,
                formatError ?? "这个按键组合不可用。",
                keepHotkey: false);
            return;
        }

        string? availabilityError =
            ValidateHotkeyRequested?.Invoke(binding.Gesture);
        if (!string.IsNullOrWhiteSpace(availabilityError))
        {
            SetUnavailable(
                binding.Gesture,
                availabilityError,
                keepHotkey: true);
            return;
        }

        _selectedHotkey = binding.Gesture;
        _candidateAvailable = true;
        HotkeyTextBox.Text = HotkeyOptions.GetDisplayName(_selectedHotkey);
        AvailabilityIcon.Visibility = Visibility.Collapsed;
        SaveButton.IsEnabled = true;
        SetHint("快捷键可用，点击“保存”后生效。", isError: false);
    }

    private void ClearHotkey_Click(object sender, RoutedEventArgs e)
    {
        SetNoHotkey("快捷键已关闭。", isError: false);
    }

    private void Save_Click(object sender, RoutedEventArgs e)
    {
        if (!_candidateAvailable)
        {
            return;
        }

        string? errorMessage = ApplyHotkeyRequested?.Invoke(_selectedHotkey);
        if (!string.IsNullOrWhiteSpace(errorMessage))
        {
            SetUnavailable(
                HotkeyOptions.GetDisplayName(_selectedHotkey),
                errorMessage,
                keepHotkey: true);
            return;
        }

        SetHint("保存成功，当前设置已经生效。", isError: false);
        WpfMessageBox.Show(
            this,
            "快捷键设置已保存。",
            "保存成功",
            MessageBoxButton.OK,
            MessageBoxImage.Information);
    }

    private void Cancel_Click(object sender, RoutedEventArgs e)
    {
        DialogResult = false;
    }

    private void BeginCapture()
    {
        StopCapture();
        _isCapturing = true;
        _selectedHotkey = HotkeyOptions.None;
        _candidateAvailable = false;
        HotkeyTextBox.Text = string.Empty;
        AvailabilityIcon.Visibility = Visibility.Collapsed;
        SaveButton.IsEnabled = false;
        SetHint("正在监听，请按下组合键并全部松开…", isError: false);
        HotkeyTextBox.Focus();
    }

    private void SetNoHotkey(string message, bool isError)
    {
        StopCapture();
        _selectedHotkey = HotkeyOptions.None;
        _candidateAvailable = true;
        HotkeyTextBox.Text = HotkeyOptions.GetDisplayName(_selectedHotkey);
        AvailabilityIcon.Visibility = Visibility.Collapsed;
        SaveButton.IsEnabled = true;
        SetHint(message, isError);
    }

    private void SetUnavailable(
        string display,
        string message,
        bool keepHotkey)
    {
        _selectedHotkey = keepHotkey
            ? HotkeyOptions.Normalize(display)
            : HotkeyOptions.None;
        _candidateAvailable = false;
        HotkeyTextBox.Text = display;
        AvailabilityIcon.Visibility = Visibility.Visible;
        SaveButton.IsEnabled = false;
        SetHint($"快捷键不可用：{message}", isError: true);
    }

    private void ShowListeningState()
    {
        string display = HotkeyOptions.FormatPressed(_pressedKeyOrder);
        HotkeyTextBox.Text = display;
        AvailabilityIcon.Visibility = Visibility.Collapsed;
        SaveButton.IsEnabled = false;
        SetHint(
            string.IsNullOrWhiteSpace(display)
                ? "正在监听，请按下组合键并全部松开…"
                : $"正在监听：{display}",
            isError: false);
    }

    private void StopCapture()
    {
        _releaseTimer.Stop();
        _pressedKeys.Clear();
        _pressedKeyOrder.Clear();
        _lastObservedKeys.Clear();
        _isCapturing = false;
    }

    private static Key GetEventKey(WpfKeyEventArgs e)
    {
        return e.Key == Key.System ? e.SystemKey : e.Key;
    }

    private void SetHint(string message, bool isError)
    {
        HintText.Text = message;
        HintText.Foreground = isError ? WpfBrushes.Firebrick : WpfBrushes.Gray;
    }
}

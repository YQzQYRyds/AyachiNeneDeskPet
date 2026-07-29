using System.ComponentModel;
using System.Windows;
using System.Windows.Input;
using AyachiNeneDeskPet.Models;
using AyachiNeneDeskPet.Services;
using Application = System.Windows.Application;
using MessageBox = System.Windows.MessageBox;
using Point = System.Windows.Point;
using Size = System.Windows.Size;

namespace AyachiNeneDeskPet.Views;

public partial class MainWindow : Window
{
    private static readonly Size BaseWindowSize = new(320, 480);

    private readonly CharacterAssetService _characterAssetService;
    private readonly PetSettings _settings;
    private readonly SettingsService _settingsService;
    private readonly WindowInteropService _windowInteropService;
    private readonly WindowPlacementService _windowPlacementService;
    private bool _isInitialized;

    public MainWindow(
        PetSettings settings,
        SettingsService settingsService,
        WindowPlacementService windowPlacementService,
        WindowInteropService windowInteropService,
        CharacterAssetService characterAssetService)
    {
        _settings = settings;
        _settingsService = settingsService;
        _windowPlacementService = windowPlacementService;
        _windowInteropService = windowInteropService;
        _characterAssetService = characterAssetService;
        InitializeComponent();
    }

    public event EventHandler? PetStateChanged;

    public bool PetIsVisible => _settings.IsVisible;

    public bool IsPaused => _settings.IsPaused;

    public bool IsClickThrough => _settings.ClickThrough;

    public string Scale => _settings.Scale;

    private void Window_Loaded(object sender, RoutedEventArgs e)
    {
        try
        {
            CharacterImage.Source = _characterAssetService.LoadIdleImage();
        }
        catch (Exception exception)
        {
            MessageBox.Show(
                this,
                $"无法加载绫地宁宁角色图片。\n\n{exception.Message}",
                "绫地宁宁桌宠启动失败",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
            Application.Current.Shutdown();
            return;
        }

        Size windowSize = ApplyScale(_settings.Scale);
        Point initialPosition =
            _windowPlacementService.GetInitialPosition(_settings, windowSize);

        SetPosition(initialPosition);
        _isInitialized = true;

        if (_settings.ClickThrough
            && !_windowInteropService.TrySetClickThrough(this, true, out string? errorMessage))
        {
            _settings.ClickThrough = false;
            SaveSettings(showError: false);
            MessageBox.Show(
                this,
                $"无法开启点击穿透。\n\n{errorMessage}",
                "绫地宁宁桌宠",
                MessageBoxButton.OK,
                MessageBoxImage.Warning);
        }

        Opacity = 1;

        if (!_settings.IsVisible)
        {
            Hide();
        }
    }

    private void Window_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (e.ChangedButton != MouseButton.Left)
        {
            return;
        }

        try
        {
            DragMove();
        }
        catch (InvalidOperationException)
        {
            return;
        }

        SetPosition(
            _windowPlacementService.Constrain(
                new Point(Left, Top),
                GetWindowSize()));
        SaveSettings(showError: true);
    }

    private void RestoreDefaultPosition_Click(object sender, RoutedEventArgs e)
    {
        RestoreDefaultPosition();
    }

    private void ExitApplication_Click(object sender, RoutedEventArgs e)
    {
        Application.Current.Shutdown();
    }

    private void Window_Closing(object? sender, CancelEventArgs e)
    {
        if (!_isInitialized)
        {
            return;
        }

        Point finalPosition = _windowPlacementService.Constrain(
            new Point(Left, Top),
            GetWindowSize());
        SetPosition(finalPosition);

        _settings.Left = finalPosition.X;
        _settings.Top = finalPosition.Y;
        _settings.HasSavedPosition = true;

        if (!_settingsService.TrySave(_settings, out string? errorMessage))
        {
            MessageBox.Show(
                $"无法保存绫地宁宁桌宠设置。\n\n配置文件：{_settingsService.SettingsFilePath}\n\n{errorMessage}",
                "绫地宁宁桌宠设置保存失败",
                MessageBoxButton.OK,
                MessageBoxImage.Warning);
        }
    }

    public void ShowPet()
    {
        if (!IsVisible)
        {
            Show();
        }

        EnsureVisible();
        _settings.IsVisible = true;
        SaveSettings(showError: true);
        PetStateChanged?.Invoke(this, EventArgs.Empty);

        if (!_settings.ClickThrough)
        {
            Activate();
        }
    }

    public void HidePet()
    {
        _settings.IsVisible = false;
        Hide();
        SaveSettings(showError: true);
        PetStateChanged?.Invoke(this, EventArgs.Empty);
    }

    public void SetPaused(bool isPaused)
    {
        if (_settings.IsPaused == isPaused)
        {
            return;
        }

        _settings.IsPaused = isPaused;
        SaveSettings(showError: true);
        PetStateChanged?.Invoke(this, EventArgs.Empty);
    }

    public void ToggleClickThrough()
    {
        SetClickThrough(!_settings.ClickThrough);
    }

    public void SetClickThrough(bool isEnabled)
    {
        if (_settings.ClickThrough == isEnabled)
        {
            return;
        }

        if (!_windowInteropService.TrySetClickThrough(
                this,
                isEnabled,
                out string? errorMessage))
        {
            MessageBox.Show(
                $"无法{(isEnabled ? "开启" : "关闭")}点击穿透。\n\n{errorMessage}",
                "绫地宁宁桌宠",
                MessageBoxButton.OK,
                MessageBoxImage.Warning);
            return;
        }

        _settings.ClickThrough = isEnabled;
        SaveSettings(showError: true);
        PetStateChanged?.Invoke(this, EventArgs.Empty);
    }

    public void SetScale(string scale)
    {
        if (!PetScaleOptions.IsSupported(scale) || _settings.Scale == scale)
        {
            return;
        }

        _settings.Scale = scale;
        Size newSize = ApplyScale(scale);
        SetPosition(
            _windowPlacementService.Constrain(
                new Point(Left, Top),
                newSize));
        SaveSettings(showError: true);
        PetStateChanged?.Invoke(this, EventArgs.Empty);
    }

    public void RestoreDefaultPosition()
    {
        SetPosition(
            _windowPlacementService.GetDefaultPosition(GetWindowSize()));
        SaveSettings(showError: true);
        PetStateChanged?.Invoke(this, EventArgs.Empty);
    }

    public void EnsureVisible()
    {
        SetPosition(
            _windowPlacementService.Constrain(
                new Point(Left, Top),
                GetWindowSize()));
    }

    private Size ApplyScale(string scale)
    {
        double factor = scale == PetScaleOptions.Auto
            ? _windowPlacementService.GetAutomaticScaleFactor(BaseWindowSize)
            : PetScaleOptions.GetScaleFactor(scale);
        Size size = new(
            BaseWindowSize.Width * factor,
            BaseWindowSize.Height * factor);

        Width = size.Width;
        Height = size.Height;
        return size;
    }

    private void SaveSettings(bool showError)
    {
        if (!_isInitialized)
        {
            return;
        }

        Point position = _windowPlacementService.Constrain(
            new Point(Left, Top),
            GetWindowSize());
        SetPosition(position);
        _settings.Left = position.X;
        _settings.Top = position.Y;
        _settings.HasSavedPosition = true;

        if (!_settingsService.TrySave(_settings, out string? errorMessage) && showError)
        {
            MessageBox.Show(
                $"无法保存绫地宁宁桌宠设置。\n\n配置文件：{_settingsService.SettingsFilePath}\n\n{errorMessage}",
                "绫地宁宁桌宠设置保存失败",
                MessageBoxButton.OK,
                MessageBoxImage.Warning);
        }
    }

    private Size GetWindowSize()
    {
        double width = double.IsFinite(Width) && Width > 0 ? Width : ActualWidth;
        double height = double.IsFinite(Height) && Height > 0 ? Height : ActualHeight;
        return new Size(width, height);
    }

    private void SetPosition(Point position)
    {
        Left = position.X;
        Top = position.Y;
    }
}

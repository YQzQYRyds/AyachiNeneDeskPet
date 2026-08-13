using System.ComponentModel;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using AyachiNeneDeskPet.Models;
using AyachiNeneDeskPet.Services;
using Application = System.Windows.Application;
using MessageBox = System.Windows.MessageBox;
using MouseEventArgs = System.Windows.Input.MouseEventArgs;
using Point = System.Windows.Point;
using Size = System.Windows.Size;

namespace AyachiNeneDeskPet.Views;

public partial class MainWindow : Window
{
    private readonly AppLogService _logService;
    private readonly CharacterAssetService _characterAssetService;
    private readonly DispatcherTimer _clickResetTimer;
    private readonly Queue<DateTimeOffset> _recentClicks = [];
    private readonly PetSettings _settings;
    private readonly SettingsService _settingsService;
    private readonly WindowInteropService _windowInteropService;
    private readonly WindowPlacementService _windowPlacementService;
    private AnimationService? _animationService;
    private BubbleWindow? _bubbleWindow;
    private DialogueService? _dialogueService;
    private PetStateMachine? _stateMachine;
    private Size _baseWindowSize = new(320, 480);
    private Point _pressCursorPosition;
    private Point _pressWindowPosition;
    private DateTimeOffset _lastAcceptedClick = DateTimeOffset.MinValue;
    private bool _isClosing;
    private bool _isDragging;
    private bool _isInitialized;
    private bool _isPointerPressed;

    public MainWindow(
        PetSettings settings,
        SettingsService settingsService,
        WindowPlacementService windowPlacementService,
        WindowInteropService windowInteropService,
        CharacterAssetService characterAssetService,
        AppLogService logService)
    {
        _settings = settings;
        _settingsService = settingsService;
        _windowPlacementService = windowPlacementService;
        _windowInteropService = windowInteropService;
        _characterAssetService = characterAssetService;
        _logService = logService;
        InitializeComponent();
        _clickResetTimer = new DispatcherTimer(
            DispatcherPriority.Normal,
            Dispatcher)
        {
            Interval = TimeSpan.FromMilliseconds(
                _characterAssetService.Config.AngryClickWindowMilliseconds)
        };
        _clickResetTimer.Tick += ClickResetTimer_Tick;
    }

    public event EventHandler? PetStateChanged;

    public event EventHandler? SettingsRequested;

    public bool PetIsVisible => _settings.IsVisible;

    public bool IsPaused => _settings.IsPaused;

    public bool IsClickThrough => _settings.ClickThrough;

    public string Scale => _settings.Scale;

    public string Hotkey => _settings.Hotkey;

    public PetSettings CurrentSettings => _settings;

    private void Window_Loaded(object sender, RoutedEventArgs e)
    {
        try
        {
            CharacterConfig config = _characterAssetService.Config;
            _baseWindowSize = new(
                config.DefaultWidth,
                _characterAssetService.GetDefaultHeight());
            _dialogueService = new DialogueService(_characterAssetService.Dialogues);
            _bubbleWindow = new BubbleWindow(
                config,
                _windowInteropService,
                _logService);
            _animationService = new AnimationService(
                CharacterImage,
                _characterAssetService,
                _logService);
            _stateMachine = new PetStateMachine(
                _animationService,
                Dispatcher);
            _stateMachine.Start();
        }
        catch (Exception exception)
        {
            _logService.Error("动画系统初始化失败。", exception);
            MessageBox.Show(
                this,
                $"无法初始化绫地宁宁动画。\n\n{exception.Message}",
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

        if (_settings.IsPaused)
        {
            _stateMachine?.SetPaused(true);
        }

        Opacity = 1;

        if (!_settings.IsVisible)
        {
            Hide();
            return;
        }

        ShowDialogue("startup");
    }

    private void Window_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (e.ChangedButton != MouseButton.Left || _isPointerPressed)
        {
            return;
        }

        _isPointerPressed = true;
        _isDragging = false;
        _pressCursorPosition = GetCursorScreenPosition(e);
        _pressWindowPosition = new Point(Left, Top);
        CaptureMouse();
        e.Handled = true;
    }

    private void Window_MouseMove(object sender, MouseEventArgs e)
    {
        if (!_isPointerPressed || e.LeftButton != MouseButtonState.Pressed)
        {
            return;
        }

        Point cursorPosition = GetCursorScreenPosition(e);
        Vector movement = cursorPosition - _pressCursorPosition;

        if (!_isDragging
            && (Math.Abs(movement.X) >= SystemParameters.MinimumHorizontalDragDistance
                || Math.Abs(movement.Y) >= SystemParameters.MinimumVerticalDragDistance))
        {
            _isDragging = true;
            if (!_settings.IsPaused)
            {
                _stateMachine?.RequestState(PetState.Drag, force: true);
                ShowDialogue("drag");
            }
        }

        if (!_isDragging)
        {
            return;
        }

        Point desired = new(
            _pressWindowPosition.X + movement.X,
            _pressWindowPosition.Y + movement.Y);
        SetPosition(
            _windowPlacementService.Constrain(
                desired,
                GetWindowSize()));
        e.Handled = true;
    }

    private void Window_MouseLeftButtonUp(object sender, MouseButtonEventArgs e)
    {
        if (!_isPointerPressed || e.ChangedButton != MouseButton.Left)
        {
            return;
        }

        bool wasDragging = _isDragging;
        _isPointerPressed = false;
        _isDragging = false;
        if (IsMouseCaptured)
        {
            ReleaseMouseCapture();
        }

        if (wasDragging)
        {
            if (!_settings.IsPaused)
            {
                _stateMachine?.RequestState(PetState.Idle, force: true);
            }

            SaveSettings(showError: true);
        }
        else if (!_settings.IsPaused)
        {
            HandleClick();
        }

        e.Handled = true;
    }

    private void Window_LostMouseCapture(object sender, MouseEventArgs e)
    {
        if (!_isPointerPressed)
        {
            return;
        }

        bool wasDragging = _isDragging;
        _isPointerPressed = false;
        _isDragging = false;
        if (wasDragging)
        {
            if (!_settings.IsPaused)
            {
                _stateMachine?.RequestState(PetState.Idle, force: true);
            }

            SaveSettings(showError: false);
        }
    }

    private void HandleClick()
    {
        CharacterConfig config = _characterAssetService.Config;
        DateTimeOffset now = DateTimeOffset.UtcNow;
        DateTimeOffset clickWindowStart =
            now - TimeSpan.FromMilliseconds(config.AngryClickWindowMilliseconds);

        while (_recentClicks.Count > 0 && _recentClicks.Peek() < clickWindowStart)
        {
            _recentClicks.Dequeue();
        }

        _recentClicks.Enqueue(now);
        _clickResetTimer.Stop();
        _clickResetTimer.Start();
        if (_recentClicks.Count >= config.AngryClickThreshold)
        {
            _recentClicks.Clear();
            _clickResetTimer.Stop();
            _lastAcceptedClick = now;
            _stateMachine?.RequestState(PetState.Angry, force: true);
            ShowDialogue("angry");
            return;
        }

        TimeSpan cooldown =
            TimeSpan.FromMilliseconds(config.ClickCooldownMilliseconds);
        if (now - _lastAcceptedClick < cooldown)
        {
            return;
        }

        if (_stateMachine?.RequestState(PetState.Touch) == true)
        {
            _lastAcceptedClick = now;
            ShowDialogue("click");
        }
    }

    private void RestoreDefaultPosition_Click(object sender, RoutedEventArgs e)
    {
        RestoreDefaultPosition();
    }

    private void OpenSettings_Click(object sender, RoutedEventArgs e)
    {
        SettingsRequested?.Invoke(this, EventArgs.Empty);
    }

    private void ExitApplication_Click(object sender, RoutedEventArgs e)
    {
        Application.Current.Shutdown();
    }

    private void Window_Closing(object? sender, CancelEventArgs e)
    {
        if (_isClosing)
        {
            return;
        }

        _isClosing = true;
        _clickResetTimer.Stop();
        _clickResetTimer.Tick -= ClickResetTimer_Tick;
        _recentClicks.Clear();
        _stateMachine?.Dispose();
        _animationService?.Dispose();
        _bubbleWindow?.Dispose();
        _stateMachine = null;
        _animationService = null;
        _bubbleWindow = null;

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
        bool wasHidden = !_settings.IsVisible || !IsVisible;
        if (!IsVisible)
        {
            Show();
        }

        EnsureVisible();
        _settings.IsVisible = true;
        SaveSettings(showError: true);
        PetStateChanged?.Invoke(this, EventArgs.Empty);

        if (wasHidden && !_settings.IsPaused)
        {
            _stateMachine?.RequestState(PetState.Wake, force: true);
            ShowDialogue("wake");
        }

        if (!_settings.ClickThrough)
        {
            Activate();
        }
    }

    public void HidePet()
    {
        CancelPointerInteraction();
        _bubbleWindow?.HideBubble();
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

        CancelPointerInteraction();
        _settings.IsPaused = isPaused;
        _stateMachine?.SetPaused(isPaused);
        if (isPaused)
        {
            _bubbleWindow?.HideBubble();
        }
        else
        {
            ShowDialogue("wake");
        }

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

        if (isEnabled)
        {
            CancelPointerInteraction();
        }

        _settings.ClickThrough = isEnabled;
        SaveSettings(showError: true);
        PetStateChanged?.Invoke(this, EventArgs.Empty);
    }

    public void SetHotkey(string hotkey)
    {
        _settings.Hotkey = HotkeyOptions.Normalize(hotkey);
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
            ? _windowPlacementService.GetAutomaticScaleFactor(_baseWindowSize)
            : PetScaleOptions.GetScaleFactor(scale);
        Size size = new(
            _baseWindowSize.Width * factor,
            _baseWindowSize.Height * factor);

        Width = size.Width;
        Height = size.Height;
        UpdateBubblePosition();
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
        UpdateBubblePosition();
    }

    private void ShowDialogue(string category)
    {
        if (!_settings.IsVisible || _settings.IsPaused)
        {
            return;
        }

        string? text = _dialogueService?.Choose(category);
        if (string.IsNullOrWhiteSpace(text))
        {
            return;
        }

        _bubbleWindow?.ShowMessage(text, Left, Top, GetWindowSize().Width);
    }

    private void UpdateBubblePosition()
    {
        _bubbleWindow?.UpdatePosition(Left, Top, GetWindowSize().Width);
    }

    private Point GetCursorScreenPosition(MouseEventArgs e)
    {
        Point devicePoint = PointToScreen(e.GetPosition(this));
        PresentationSource? source = PresentationSource.FromVisual(this);
        Matrix transform = source?.CompositionTarget?.TransformFromDevice
                           ?? Matrix.Identity;
        return transform.Transform(devicePoint);
    }

    private void CancelPointerInteraction()
    {
        bool wasDragging = _isDragging;
        _isPointerPressed = false;
        _isDragging = false;
        if (IsMouseCaptured)
        {
            ReleaseMouseCapture();
        }

        if (wasDragging && !_settings.IsPaused)
        {
            _stateMachine?.RequestState(PetState.Idle, force: true);
        }
    }

    private void ClickResetTimer_Tick(object? sender, EventArgs e)
    {
        _clickResetTimer.Stop();
        _recentClicks.Clear();
    }
}

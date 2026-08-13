using System.Windows;
using System.ComponentModel;
using AyachiNeneDeskPet.Models;
using AyachiNeneDeskPet.Services;
using AyachiNeneDeskPet.Views;
using Application = System.Windows.Application;
using MessageBox = System.Windows.MessageBox;

namespace AyachiNeneDeskPet;

public partial class App : Application
{
    private AppLogService? _logService;
    private GlobalHotkeyService? _globalHotkeyService;
    private SingleInstanceService? _singleInstanceService;
    private SettingsService? _settingsService;
    private TrayService? _trayService;
    private MainWindow? _petWindow;

    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        SettingsService settingsService = new();
        _settingsService = settingsService;
        _logService = new AppLogService(settingsService.SettingsDirectoryPath);
        _singleInstanceService = new SingleInstanceService(_logService);

        if (!_singleInstanceService.TryAcquirePrimaryInstance())
        {
            bool notified = await _singleInstanceService.NotifyPrimaryInstanceAsync();
            if (!notified)
            {
                MessageBox.Show(
                    "绫地宁宁桌宠已经在运行，但无法通知现有实例。请从系统托盘中打开它。",
                    "绫地宁宁桌宠",
                    MessageBoxButton.OK,
                    MessageBoxImage.Warning);
            }

            Shutdown();
            return;
        }

        PetSettings settings = settingsService.Load();
        WindowPlacementService placementService = new();
        WindowInteropService interopService = new();
        CharacterAssetService characterAssetService = new(_logService);

        _petWindow = new MainWindow(
            settings,
            settingsService,
            placementService,
            interopService,
            characterAssetService,
            _logService);
        MainWindow = _petWindow;

        string trayIconPath = System.IO.Path.Combine(
            AppContext.BaseDirectory,
            "Assets",
            "Icons",
            "app.ico");

        try
        {
            _trayService = new TrayService(trayIconPath);
        }
        catch (Exception exception)
        {
            _logService.Error("无法创建系统托盘图标。", exception);
            MessageBox.Show(
                $"无法创建系统托盘图标。\n\n{exception.Message}",
                "绫地宁宁桌宠启动失败",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
            Shutdown();
            return;
        }

        WireTrayCommands(_trayService, _petWindow, ShowSettings);
        _petWindow.PetStateChanged += PetWindow_StateChanged;
        _petWindow.SettingsRequested += PetWindow_SettingsRequested;
        _petWindow.Closing += PetWindow_Closing;
        _petWindow.Show();
        UpdateTrayState();

        _globalHotkeyService = new GlobalHotkeyService(_logService);
        string? hotkeyError = RegisterConfiguredHotkey(_petWindow.Hotkey);
        if (hotkeyError is not null)
        {
            MessageBox.Show(
                $"无法注册全局快捷键 {_petWindow.Hotkey}。\n\n{hotkeyError}\n\n"
                + $"错误已记录到：{_logService.LogFilePath}",
                "绫地宁宁桌宠快捷键不可用",
                MessageBoxButton.OK,
                MessageBoxImage.Warning);
        }

        _singleInstanceService.StartListening(() =>
        {
            Dispatcher.BeginInvoke(() => _petWindow?.ShowPet());
        });
    }

    protected override void OnExit(ExitEventArgs e)
    {
        _globalHotkeyService?.Dispose();
        _trayService?.Dispose();
        _singleInstanceService?.Dispose();
        if (_petWindow is not null)
        {
            _petWindow.PetStateChanged -= PetWindow_StateChanged;
            _petWindow.SettingsRequested -= PetWindow_SettingsRequested;
            _petWindow.Closing -= PetWindow_Closing;
        }

        base.OnExit(e);
    }

    private static void WireTrayCommands(
        TrayService tray,
        MainWindow window,
        Action showSettings)
    {
        tray.ShowRequested += (_, _) => window.ShowPet();
        tray.HideRequested += (_, _) => window.HidePet();
        tray.PauseRequested += (_, _) => window.SetPaused(true);
        tray.ResumeRequested += (_, _) => window.SetPaused(false);
        tray.EnableClickThroughRequested += (_, _) => window.SetClickThrough(true);
        tray.DisableClickThroughRequested += (_, _) => window.SetClickThrough(false);
        tray.RestoreDefaultPositionRequested += (_, _) => window.RestoreDefaultPosition();
        tray.ScaleRequested += (_, scale) => window.SetScale(scale);
        tray.SettingsRequested += (_, _) => showSettings();
        tray.ExitRequested += (_, _) => Current.Shutdown();
    }

    private void PetWindow_SettingsRequested(object? sender, EventArgs e)
    {
        ShowSettings();
    }

    private void ShowSettings()
    {
        if (_petWindow is null)
        {
            return;
        }

        SettingsWindow settingsWindow = new(_petWindow.Hotkey)
        {
            ApplyHotkeyRequested = TryApplyHotkeySetting,
            ValidateHotkeyRequested = ValidateHotkeySetting
        };
        settingsWindow.ShowDialog();
    }

    private string? ValidateHotkeySetting(string requestedHotkey)
    {
        if (_petWindow is null || _globalHotkeyService is null)
        {
            return "桌宠还没有完成初始化。";
        }

        if (!HotkeyOptions.TryParse(
                requestedHotkey,
                out HotkeyBinding requestedBinding))
        {
            return "快捷键格式无效。";
        }

        if (string.Equals(
                _petWindow.Hotkey,
                requestedBinding.Gesture,
                StringComparison.Ordinal))
        {
            return null;
        }

        return _globalHotkeyService.TryCheckAvailability(
                _petWindow,
                requestedBinding,
                out string? errorMessage)
            ? null
            : errorMessage ?? "Windows 拒绝注册这个快捷键。";
    }

    private string? TryApplyHotkeySetting(string requestedHotkey)
    {
        if (_petWindow is null
            || _globalHotkeyService is null
            || _settingsService is null)
        {
            return "桌宠还没有完成初始化。";
        }

        if (!HotkeyOptions.TryParse(
                requestedHotkey,
                out HotkeyBinding requestedBinding))
        {
            return "快捷键格式无效。";
        }

        string previousHotkey = _petWindow.Hotkey;
        if (string.Equals(
                previousHotkey,
                requestedBinding.Gesture,
                StringComparison.Ordinal))
        {
            return null;
        }

        string? registrationError =
            RegisterConfiguredHotkey(requestedBinding.Gesture);
        if (registrationError is not null)
        {
            string? restoreError = RegisterConfiguredHotkey(previousHotkey);
            return restoreError is null
                ? $"无法注册 {requestedBinding.Gesture}：{registrationError}"
                : $"无法注册 {requestedBinding.Gesture}：{registrationError}\n"
                  + $"原快捷键也无法恢复：{restoreError}";
        }

        _petWindow.SetHotkey(requestedBinding.Gesture);
        if (_settingsService.TrySave(
                _petWindow.CurrentSettings,
                out string? saveError))
        {
            return null;
        }

        _petWindow.SetHotkey(previousHotkey);
        string? rollbackError = RegisterConfiguredHotkey(previousHotkey);
        return rollbackError is null
            ? $"快捷键已注册，但设置保存失败：{saveError}"
            : $"设置保存失败：{saveError}\n原快捷键恢复失败：{rollbackError}";
    }

    private string? RegisterConfiguredHotkey(string hotkey)
    {
        if (_petWindow is null || _globalHotkeyService is null)
        {
            return "桌宠还没有完成初始化。";
        }

        if (!HotkeyOptions.TryParse(hotkey, out HotkeyBinding binding))
        {
            return "快捷键格式无效。";
        }

        _globalHotkeyService.Dispose();
        if (!binding.IsEnabled)
        {
            return null;
        }

        return _globalHotkeyService.TryRegister(
            _petWindow,
            _petWindow.ToggleClickThrough,
            binding,
            out string? errorMessage)
            ? null
            : errorMessage ?? "Windows 拒绝注册这个快捷键。";
    }

    private void PetWindow_StateChanged(object? sender, EventArgs e)
    {
        UpdateTrayState();
    }

    private void PetWindow_Closing(object? sender, CancelEventArgs e)
    {
        _globalHotkeyService?.Dispose();
    }

    private void UpdateTrayState()
    {
        if (_trayService is null || _petWindow is null)
        {
            return;
        }

        _trayService.UpdateState(
            _petWindow.PetIsVisible,
            _petWindow.IsPaused,
            _petWindow.IsClickThrough,
            _petWindow.Scale);
    }
}

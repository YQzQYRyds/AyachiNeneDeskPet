using System.Windows;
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
    private TrayService? _trayService;
    private MainWindow? _petWindow;

    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        SettingsService settingsService = new();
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
        CharacterAssetService characterAssetService = new();

        _petWindow = new MainWindow(
            settings,
            settingsService,
            placementService,
            interopService,
            characterAssetService);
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

        WireTrayCommands(_trayService, _petWindow);
        _petWindow.PetStateChanged += PetWindow_StateChanged;
        _petWindow.Show();
        UpdateTrayState();

        _globalHotkeyService = new GlobalHotkeyService(_logService);
        if (!_globalHotkeyService.TryRegister(
                _petWindow,
                _petWindow.ToggleClickThrough,
                out string? hotkeyError))
        {
            MessageBox.Show(
                $"无法注册全局快捷键 Ctrl + Alt + P。\n\n{hotkeyError}\n\n"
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
        base.OnExit(e);
    }

    private static void WireTrayCommands(TrayService tray, MainWindow window)
    {
        tray.ShowRequested += (_, _) => window.ShowPet();
        tray.HideRequested += (_, _) => window.HidePet();
        tray.PauseRequested += (_, _) => window.SetPaused(true);
        tray.ResumeRequested += (_, _) => window.SetPaused(false);
        tray.EnableClickThroughRequested += (_, _) => window.SetClickThrough(true);
        tray.DisableClickThroughRequested += (_, _) => window.SetClickThrough(false);
        tray.RestoreDefaultPositionRequested += (_, _) => window.RestoreDefaultPosition();
        tray.ScaleRequested += (_, scale) => window.SetScale(scale);
        tray.ExitRequested += (_, _) => Current.Shutdown();
    }

    private void PetWindow_StateChanged(object? sender, EventArgs e)
    {
        UpdateTrayState();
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

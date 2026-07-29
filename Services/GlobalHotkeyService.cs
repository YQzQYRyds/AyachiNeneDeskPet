using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;

namespace AyachiNeneDeskPet.Services;

public sealed class GlobalHotkeyService : IDisposable
{
    private const int HotkeyMessage = 0x0312;
    private const int HotkeyId = 0x4E50;
    private const uint AltModifier = 0x0001;
    private const uint ControlModifier = 0x0002;
    private const uint NoRepeatModifier = 0x4000;
    private const uint PKey = 0x50;

    private readonly AppLogService _logService;
    private Action? _hotkeyAction;
    private HwndSource? _source;
    private nint _windowHandle;
    private bool _isRegistered;

    public GlobalHotkeyService(AppLogService logService)
    {
        _logService = logService;
    }

    public bool TryRegister(
        Window window,
        Action hotkeyAction,
        out string? errorMessage)
    {
        DisposeRegistration();

        _windowHandle = new WindowInteropHelper(window).Handle;
        _source = HwndSource.FromHwnd(_windowHandle);
        if (_windowHandle == nint.Zero || _source is null)
        {
            errorMessage = "无法获取桌宠窗口句柄。";
            _logService.Error($"注册 Ctrl + Alt + P 失败：{errorMessage}");
            return false;
        }

        _source.AddHook(WindowProcedure);
        _hotkeyAction = hotkeyAction;
        _isRegistered = RegisterHotKey(
            _windowHandle,
            HotkeyId,
            ControlModifier | AltModifier | NoRepeatModifier,
            PKey);

        if (!_isRegistered)
        {
            int errorCode = Marshal.GetLastWin32Error();
            errorMessage = new Win32Exception(errorCode).Message;
            _logService.Error(
                $"注册 Ctrl + Alt + P 失败，Win32 错误 {errorCode}：{errorMessage}");
            DisposeRegistration();
            return false;
        }

        errorMessage = null;
        return true;
    }

    public void Dispose()
    {
        DisposeRegistration();
        GC.SuppressFinalize(this);
    }

    private nint WindowProcedure(
        nint windowHandle,
        int message,
        nint wParam,
        nint lParam,
        ref bool handled)
    {
        if (message == HotkeyMessage && wParam.ToInt32() == HotkeyId)
        {
            handled = true;
            _hotkeyAction?.Invoke();
        }

        return nint.Zero;
    }

    private void DisposeRegistration()
    {
        if (_isRegistered && _windowHandle != nint.Zero)
        {
            if (!UnregisterHotKey(_windowHandle, HotkeyId))
            {
                int errorCode = Marshal.GetLastWin32Error();
                _logService.Error(
                    $"注销 Ctrl + Alt + P 失败，Win32 错误 {errorCode}。");
            }
        }

        _source?.RemoveHook(WindowProcedure);
        _source = null;
        _hotkeyAction = null;
        _windowHandle = nint.Zero;
        _isRegistered = false;
    }

    [DllImport("user32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool RegisterHotKey(
        nint windowHandle,
        int id,
        uint modifiers,
        uint virtualKey);

    [DllImport("user32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool UnregisterHotKey(nint windowHandle, int id);
}

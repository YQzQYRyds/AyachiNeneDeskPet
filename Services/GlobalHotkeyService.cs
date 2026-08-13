using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;
using AyachiNeneDeskPet.Models;

namespace AyachiNeneDeskPet.Services;

public sealed class GlobalHotkeyService : IDisposable
{
    private const int HotkeyMessage = 0x0312;
    private const int HotkeyId = 0x4E50;
    private const uint NoRepeatModifier = 0x4000;

    private readonly AppLogService _logService;
    private Action? _hotkeyAction;
    private string? _registeredGesture;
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
        HotkeyBinding binding,
        out string? errorMessage)
    {
        DisposeRegistration();

        if (!binding.IsEnabled)
        {
            errorMessage = null;
            return true;
        }

        _windowHandle = new WindowInteropHelper(window).Handle;
        _source = HwndSource.FromHwnd(_windowHandle);
        if (_windowHandle == nint.Zero || _source is null)
        {
            errorMessage = "无法获取桌宠窗口句柄。";
            _logService.Error($"注册 {binding.Gesture} 失败：{errorMessage}");
            return false;
        }

        _source.AddHook(WindowProcedure);
        _hotkeyAction = hotkeyAction;
        _isRegistered = RegisterHotKey(
            _windowHandle,
            HotkeyId,
            binding.Modifiers | NoRepeatModifier,
            binding.VirtualKey);

        if (!_isRegistered)
        {
            int errorCode = Marshal.GetLastWin32Error();
            errorMessage = new Win32Exception(errorCode).Message;
            _logService.Error(
                $"注册 {binding.Gesture} 失败，Win32 错误 {errorCode}：{errorMessage}");
            DisposeRegistration();
            return false;
        }

        _registeredGesture = binding.Gesture;
        errorMessage = null;
        return true;
    }

    public bool TryCheckAvailability(
        Window window,
        HotkeyBinding binding,
        out string? errorMessage)
    {
        errorMessage = null;
        if (!binding.IsEnabled)
        {
            return true;
        }

        nint windowHandle = new WindowInteropHelper(window).Handle;
        if (windowHandle == nint.Zero)
        {
            errorMessage = "无法获取桌宠窗口句柄。";
            return false;
        }

        const int probeHotkeyId = HotkeyId + 1;
        bool registered = RegisterHotKey(
            windowHandle,
            probeHotkeyId,
            binding.Modifiers | NoRepeatModifier,
            binding.VirtualKey);
        if (!registered)
        {
            int errorCode = Marshal.GetLastWin32Error();
            errorMessage = new Win32Exception(errorCode).Message;
            return false;
        }

        if (!UnregisterHotKey(windowHandle, probeHotkeyId))
        {
            int errorCode = Marshal.GetLastWin32Error();
            errorMessage = new Win32Exception(errorCode).Message;
            return false;
        }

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
        string registeredGesture = _registeredGesture ?? "当前快捷键";
        if (_isRegistered && _windowHandle != nint.Zero)
        {
            if (!UnregisterHotKey(_windowHandle, HotkeyId))
            {
                int errorCode = Marshal.GetLastWin32Error();
                _logService.Error(
                    $"注销 {registeredGesture} 失败，Win32 错误 {errorCode}。");
            }
        }

        _source?.RemoveHook(WindowProcedure);
        _source = null;
        _hotkeyAction = null;
        _registeredGesture = null;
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

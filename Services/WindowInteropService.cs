using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;

namespace AyachiNeneDeskPet.Services;

public sealed class WindowInteropService
{
    private const int ExtendedWindowStyleIndex = -20;
    private const long TransparentExtendedStyle = 0x00000020L;
    private const long ToolWindowExtendedStyle = 0x00000080L;
    private const long NoActivateExtendedStyle = 0x08000000L;
    private const uint NoSize = 0x0001;
    private const uint NoMove = 0x0002;
    private const uint NoZOrder = 0x0004;
    private const uint NoActivate = 0x0010;
    private const uint FrameChanged = 0x0020;

    public bool TrySetClickThrough(
        Window window,
        bool isEnabled,
        out string? errorMessage)
    {
        nint handle = new WindowInteropHelper(window).Handle;
        if (handle == nint.Zero)
        {
            errorMessage = "尚未创建桌宠窗口句柄。";
            return false;
        }

        nint currentStyle = GetWindowLongPointer(handle, ExtendedWindowStyleIndex);
        int getStyleError = Marshal.GetLastWin32Error();
        if (currentStyle == nint.Zero && getStyleError != 0)
        {
            errorMessage = new Win32Exception(getStyleError).Message;
            return false;
        }

        long styleValue = currentStyle.ToInt64();
        long updatedStyle = isEnabled
            ? styleValue | TransparentExtendedStyle
            : styleValue & ~TransparentExtendedStyle;

        if (updatedStyle == styleValue)
        {
            errorMessage = null;
            return true;
        }

        Marshal.SetLastPInvokeError(0);
        nint previousStyle = SetWindowLongPointer(
            handle,
            ExtendedWindowStyleIndex,
            new nint(updatedStyle));
        int setStyleError = Marshal.GetLastWin32Error();
        if (previousStyle == nint.Zero && setStyleError != 0)
        {
            errorMessage = new Win32Exception(setStyleError).Message;
            return false;
        }

        if (!SetWindowPos(
                handle,
                nint.Zero,
                0,
                0,
                0,
                0,
                NoMove | NoSize | NoZOrder | NoActivate | FrameChanged))
        {
            int setPositionError = Marshal.GetLastWin32Error();
            errorMessage = new Win32Exception(setPositionError).Message;
            return false;
        }

        errorMessage = null;
        return true;
    }

    public bool TryConfigureNonActivatingToolWindow(
        Window window,
        out string? errorMessage)
    {
        nint handle = new WindowInteropHelper(window).Handle;
        if (handle == nint.Zero)
        {
            errorMessage = "尚未创建窗口句柄。";
            return false;
        }

        nint currentStyle = GetWindowLongPointer(handle, ExtendedWindowStyleIndex);
        int getStyleError = Marshal.GetLastWin32Error();
        if (currentStyle == nint.Zero && getStyleError != 0)
        {
            errorMessage = new Win32Exception(getStyleError).Message;
            return false;
        }

        long updatedStyle = currentStyle.ToInt64()
                            | ToolWindowExtendedStyle
                            | NoActivateExtendedStyle;
        Marshal.SetLastPInvokeError(0);
        nint previousStyle = SetWindowLongPointer(
            handle,
            ExtendedWindowStyleIndex,
            new nint(updatedStyle));
        int setStyleError = Marshal.GetLastWin32Error();
        if (previousStyle == nint.Zero && setStyleError != 0)
        {
            errorMessage = new Win32Exception(setStyleError).Message;
            return false;
        }

        errorMessage = null;
        return true;
    }

    private static nint GetWindowLongPointer(nint windowHandle, int index)
    {
        Marshal.SetLastPInvokeError(0);
        return Environment.Is64BitProcess
            ? GetWindowLongPtr64(windowHandle, index)
            : new nint(GetWindowLong32(windowHandle, index));
    }

    private static nint SetWindowLongPointer(
        nint windowHandle,
        int index,
        nint newValue)
    {
        return Environment.Is64BitProcess
            ? SetWindowLongPtr64(windowHandle, index, newValue)
            : new nint(SetWindowLong32(windowHandle, index, newValue.ToInt32()));
    }

    [DllImport("user32.dll", EntryPoint = "GetWindowLong", SetLastError = true)]
    private static extern int GetWindowLong32(nint windowHandle, int index);

    [DllImport("user32.dll", EntryPoint = "GetWindowLongPtr", SetLastError = true)]
    private static extern nint GetWindowLongPtr64(nint windowHandle, int index);

    [DllImport("user32.dll", EntryPoint = "SetWindowLong", SetLastError = true)]
    private static extern int SetWindowLong32(
        nint windowHandle,
        int index,
        int newValue);

    [DllImport("user32.dll", EntryPoint = "SetWindowLongPtr", SetLastError = true)]
    private static extern nint SetWindowLongPtr64(
        nint windowHandle,
        int index,
        nint newValue);

    [DllImport("user32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetWindowPos(
        nint windowHandle,
        nint insertAfter,
        int x,
        int y,
        int width,
        int height,
        uint flags);
}

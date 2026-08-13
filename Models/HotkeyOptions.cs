using System.Windows.Input;

namespace AyachiNeneDeskPet.Models;

public sealed record HotkeyBinding(
    string Gesture,
    uint Modifiers,
    uint VirtualKey)
{
    public bool IsEnabled => Modifiers != 0 && VirtualKey != 0;
}

public static class HotkeyOptions
{
    public const string None = "None";

    public static string GetDisplayName(string? gesture)
    {
        return string.IsNullOrWhiteSpace(gesture) ||
               string.Equals(gesture, None, StringComparison.OrdinalIgnoreCase)
            ? "无快捷键"
            : gesture;
    }

    public static string Normalize(string? gesture)
    {
        return TryParse(gesture, out HotkeyBinding binding)
            ? binding.Gesture
            : None;
    }

    public static bool IsSupported(string? gesture)
    {
        return TryParse(gesture, out _);
    }

    public static bool TryCreate(
        ModifierKeys modifiers,
        Key key,
        out HotkeyBinding binding,
        out string? errorMessage)
    {
        binding = new HotkeyBinding(None, 0, 0);
        errorMessage = null;

        if (IsModifierKey(key))
        {
            errorMessage = "请在 Ctrl、Alt、Shift 或 Win 之外再按一个功能键。";
            return false;
        }

        if ((modifiers & (ModifierKeys.Control
                          | ModifierKeys.Alt
                          | ModifierKeys.Shift
                          | ModifierKeys.Windows)) == ModifierKeys.None)
        {
            errorMessage = "快捷键至少需要包含 Ctrl、Alt、Shift 或 Win。";
            return false;
        }

        string gesture = Format(modifiers, key);
        if (!TryParse(gesture, out binding))
        {
            errorMessage = $"不支持的按键：{gesture}。";
            return false;
        }

        return true;
    }

    public static bool TryCreate(
        IReadOnlyList<Key> pressedKeys,
        out HotkeyBinding binding,
        out string? errorMessage)
    {
        binding = new HotkeyBinding(None, 0, 0);
        errorMessage = null;

        ModifierKeys modifiers = GetModifiers(pressedKeys);
        List<Key> mainKeys = pressedKeys
            .Where(key => !IsModifierKey(key) && key != Key.None)
            .Distinct()
            .ToList();

        if (mainKeys.Count == 0)
        {
            errorMessage = "请在 Ctrl、Alt、Shift 或 Win 之外再按一个功能键。";
            return false;
        }

        if (mainKeys.Count > 1)
        {
            errorMessage = "快捷键只能包含一个主按键。";
            return false;
        }

        return TryCreate(modifiers, mainKeys[0], out binding, out errorMessage);
    }

    public static string FormatPressed(IReadOnlyList<Key> pressedKeys)
    {
        List<string> parts = [];
        ModifierKeys modifiers = GetModifiers(pressedKeys);
        AddModifierNames(parts, modifiers);

        foreach (Key key in pressedKeys)
        {
            if (!IsModifierKey(key) && key != Key.None)
            {
                parts.Add(GetKeyName(key));
            }
        }

        return parts.Count == 0 ? "" : string.Join('+', parts);
    }

    public static ModifierKeys GetModifiers(IEnumerable<Key> pressedKeys)
    {
        ModifierKeys modifiers = ModifierKeys.None;
        foreach (Key key in pressedKeys)
        {
            modifiers |= key switch
            {
                Key.LeftCtrl or Key.RightCtrl => ModifierKeys.Control,
                Key.LeftAlt or Key.RightAlt => ModifierKeys.Alt,
                Key.LeftShift or Key.RightShift => ModifierKeys.Shift,
                Key.LWin or Key.RWin => ModifierKeys.Windows,
                _ => ModifierKeys.None
            };
        }

        return modifiers;
    }

    public static string Format(ModifierKeys modifiers, Key key)
    {
        List<string> parts = [];
        AddModifierNames(parts, modifiers);

        parts.Add(GetKeyName(key));
        return string.Join('+', parts);
    }

    public static bool TryParse(string? gesture, out HotkeyBinding binding)
    {
        binding = new HotkeyBinding(None, 0, 0);
        if (string.IsNullOrWhiteSpace(gesture) ||
            string.Equals(gesture.Trim(), None, StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }

        uint modifiers = 0;
        string? keyToken = null;
        foreach (string rawPart in gesture.Split('+', StringSplitOptions.RemoveEmptyEntries))
        {
            string part = rawPart.Trim();
            switch (part.ToUpperInvariant())
            {
                case "CTRL":
                case "CONTROL":
                    modifiers |= (uint)ModifierKeys.Control;
                    break;
                case "ALT":
                    modifiers |= (uint)ModifierKeys.Alt;
                    break;
                case "SHIFT":
                    modifiers |= (uint)ModifierKeys.Shift;
                    break;
                case "WIN":
                case "WINDOWS":
                    modifiers |= (uint)ModifierKeys.Windows;
                    break;
                default:
                    if (keyToken is not null)
                    {
                        return false;
                    }

                    keyToken = part;
                    break;
            }
        }

        if (modifiers == 0 ||
            !TryParseKey(keyToken, out Key key) ||
            IsModifierKey(key))
        {
            return false;
        }

        int virtualKey = KeyInterop.VirtualKeyFromKey(key);
        if (virtualKey <= 0)
        {
            return false;
        }

        binding = new HotkeyBinding(
            Format((ModifierKeys)modifiers, key),
            modifiers,
            (uint)virtualKey);
        return true;
    }

    public static bool IsModifierKey(Key key)
    {
        return key is Key.LeftCtrl
            or Key.RightCtrl
            or Key.LeftAlt
            or Key.RightAlt
            or Key.LeftShift
            or Key.RightShift
            or Key.LWin
            or Key.RWin;
    }

    private static string GetKeyName(Key key)
    {
        if (key >= Key.D0 && key <= Key.D9)
        {
            return ((int)key - (int)Key.D0).ToString();
        }

        if (key >= Key.NumPad0 && key <= Key.NumPad9)
        {
            return $"NumPad{(int)key - (int)Key.NumPad0}";
        }

        return key switch
        {
            Key.Escape => "Esc",
            Key.Return => "Enter",
            Key.Back => "Backspace",
            Key.Prior => "PageUp",
            Key.Next => "PageDown",
            Key.Space => "Space",
            _ => key.ToString()
        };
    }

    private static void AddModifierNames(
        ICollection<string> parts,
        ModifierKeys modifiers)
    {
        if ((modifiers & ModifierKeys.Control) != ModifierKeys.None)
        {
            parts.Add("Ctrl");
        }

        if ((modifiers & ModifierKeys.Alt) != ModifierKeys.None)
        {
            parts.Add("Alt");
        }

        if ((modifiers & ModifierKeys.Shift) != ModifierKeys.None)
        {
            parts.Add("Shift");
        }

        if ((modifiers & ModifierKeys.Windows) != ModifierKeys.None)
        {
            parts.Add("Win");
        }
    }

    private static bool TryParseKey(string? token, out Key key)
    {
        key = Key.None;
        if (string.IsNullOrWhiteSpace(token))
        {
            return false;
        }

        string normalized = token.Trim();
        if (normalized.Length == 1 &&
            char.IsDigit(normalized[0]))
        {
            key = (Key)((int)Key.D0 + (normalized[0] - '0'));
            return true;
        }

        if (normalized.StartsWith("NumPad", StringComparison.OrdinalIgnoreCase) &&
            int.TryParse(normalized[6..], out int number) &&
            number is >= 0 and <= 9)
        {
            key = (Key)((int)Key.NumPad0 + number);
            return true;
        }

        if (string.Equals(normalized, "Esc", StringComparison.OrdinalIgnoreCase))
        {
            key = Key.Escape;
            return true;
        }

        if (string.Equals(normalized, "Enter", StringComparison.OrdinalIgnoreCase))
        {
            key = Key.Return;
            return true;
        }

        if (string.Equals(normalized, "Backspace", StringComparison.OrdinalIgnoreCase))
        {
            key = Key.Back;
            return true;
        }

        if (string.Equals(normalized, "PageUp", StringComparison.OrdinalIgnoreCase))
        {
            key = Key.Prior;
            return true;
        }

        if (string.Equals(normalized, "PageDown", StringComparison.OrdinalIgnoreCase))
        {
            key = Key.Next;
            return true;
        }

        if (string.Equals(normalized, "Space", StringComparison.OrdinalIgnoreCase))
        {
            key = Key.Space;
            return true;
        }

        return Enum.TryParse(normalized, ignoreCase: true, out key)
               && key != Key.None
               && key != Key.System;
    }
}

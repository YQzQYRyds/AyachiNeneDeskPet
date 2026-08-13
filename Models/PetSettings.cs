using System.Text.Json.Serialization;

namespace AyachiNeneDeskPet.Models;

public sealed class PetSettings
{
    public bool IsVisible { get; set; } = true;

    public bool IsPaused { get; set; }

    public bool ClickThrough { get; set; }

    public string Scale { get; set; } = PetScaleOptions.Auto;

    public string Hotkey { get; set; } = HotkeyOptions.None;

    public double Left { get; set; }

    public double Top { get; set; }

    [JsonIgnore]
    public bool HasSavedPosition { get; set; }
}

public static class PetScaleOptions
{
    public const string Auto = "Auto";
    public const string Percent50 = "50%";
    public const string Percent75 = "75%";
    public const string Percent100 = "100%";
    public const string Percent125 = "125%";
    public const string Percent150 = "150%";

    public static IReadOnlyList<string> All { get; } =
    [
        Auto,
        Percent50,
        Percent75,
        Percent100,
        Percent125,
        Percent150
    ];

    public static bool IsSupported(string? scale)
    {
        return scale is not null && All.Contains(scale, StringComparer.Ordinal);
    }

    public static double GetScaleFactor(string scale)
    {
        return scale switch
        {
            Percent50 => 0.5,
            Percent75 => 0.75,
            Percent100 => 1.0,
            Percent125 => 1.25,
            Percent150 => 1.5,
            _ => 1.0
        };
    }

    public static string GetDisplayName(string scale)
    {
        return scale == Auto ? "自动缩放" : scale;
    }
}

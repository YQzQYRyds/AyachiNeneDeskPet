using System.IO;
using System.Security;
using System.Text;
using System.Text.Json;
using AyachiNeneDeskPet.Models;

namespace AyachiNeneDeskPet.Services;

public sealed class SettingsService
{
    private const string ApplicationFolderName = "AyachiNeneDeskPet";
    private const string LegacyApplicationFolderName = "DesktopPet";
    private const string SettingsFileName = "settings.json";

    private static readonly JsonSerializerOptions SerializerOptions = new()
    {
        WriteIndented = true
    };

    public SettingsService()
    {
        string localApplicationData =
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        if (string.IsNullOrWhiteSpace(localApplicationData))
        {
            localApplicationData = Path.GetTempPath();
        }

        SettingsFilePath = Path.Combine(
            localApplicationData,
            ApplicationFolderName,
            SettingsFileName);
        SettingsDirectoryPath = Path.GetDirectoryName(SettingsFilePath)
            ?? Path.Combine(Path.GetTempPath(), ApplicationFolderName);
        LegacySettingsFilePath = Path.Combine(
            localApplicationData,
            LegacyApplicationFolderName,
            SettingsFileName);
    }

    public string SettingsFilePath { get; }

    public string SettingsDirectoryPath { get; }

    private string LegacySettingsFilePath { get; }

    public PetSettings Load()
    {
        try
        {
            string? path = GetExistingSettingsPath();
            if (path is null)
            {
                return CreateDefaultSettings();
            }

            string json = File.ReadAllText(path, Encoding.UTF8);
            PetSettings? settings = JsonSerializer.Deserialize<PetSettings>(
                json,
                SerializerOptions);

            if (settings is null
                || !double.IsFinite(settings.Left)
                || !double.IsFinite(settings.Top)
                || !PetScaleOptions.IsSupported(settings.Scale))
            {
                return CreateDefaultSettings();
            }

            settings.Hotkey = HotkeyOptions.Normalize(settings.Hotkey);
            settings.HasSavedPosition = true;
            return settings;
        }
        catch (Exception exception) when (IsRecoverableSettingsException(exception))
        {
            return CreateDefaultSettings();
        }
    }

    public bool TrySave(PetSettings settings, out string? errorMessage)
    {
        string temporaryFilePath = SettingsFilePath + ".tmp";

        try
        {
            if (!double.IsFinite(settings.Left) || !double.IsFinite(settings.Top))
            {
                errorMessage = "窗口位置不是有效数字。";
                return false;
            }

            if (!PetScaleOptions.IsSupported(settings.Scale))
            {
                errorMessage = "角色缩放比例无效。";
                return false;
            }

            if (!HotkeyOptions.IsSupported(settings.Hotkey))
            {
                errorMessage = "快捷键配置无效。";
                return false;
            }

            string? settingsDirectory = Path.GetDirectoryName(SettingsFilePath);
            if (string.IsNullOrWhiteSpace(settingsDirectory))
            {
                errorMessage = "无法确定配置文件目录。";
                return false;
            }

            Directory.CreateDirectory(settingsDirectory);

            string json = JsonSerializer.Serialize(settings, SerializerOptions);
            File.WriteAllText(
                temporaryFilePath,
                json,
                new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
            File.Move(temporaryFilePath, SettingsFilePath, overwrite: true);

            errorMessage = null;
            return true;
        }
        catch (Exception exception) when (IsRecoverableSettingsException(exception))
        {
            TryDeleteTemporaryFile(temporaryFilePath);
            errorMessage = exception.Message;
            return false;
        }
    }

    private string? GetExistingSettingsPath()
    {
        if (File.Exists(SettingsFilePath))
        {
            return SettingsFilePath;
        }

        return File.Exists(LegacySettingsFilePath)
            ? LegacySettingsFilePath
            : null;
    }

    private static PetSettings CreateDefaultSettings()
    {
        return new PetSettings
        {
            IsVisible = true,
            IsPaused = false,
            ClickThrough = false,
            Scale = PetScaleOptions.Auto,
            Hotkey = HotkeyOptions.None,
            Left = 0,
            Top = 0,
            HasSavedPosition = false
        };
    }

    private static bool IsRecoverableSettingsException(Exception exception)
    {
        return exception is IOException
            or UnauthorizedAccessException
            or SecurityException
            or JsonException
            or NotSupportedException
            or ArgumentException;
    }

    private static void TryDeleteTemporaryFile(string path)
    {
        try
        {
            if (File.Exists(path))
            {
                File.Delete(path);
            }
        }
        catch (Exception exception) when (
            exception is IOException or UnauthorizedAccessException)
        {
            // A stale temporary file is harmless and can be replaced next time.
        }
    }
}

using System.IO;
using System.Security;
using System.Text;
using System.Text.Json;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using AyachiNeneDeskPet.Models;

namespace AyachiNeneDeskPet.Services;

public sealed class CharacterAssetService
{
    public const string DefaultCharacterId = "AyachiNene";

    private static readonly JsonSerializerOptions SerializerOptions = new()
    {
        PropertyNameCaseInsensitive = true
    };

    private readonly Dictionary<PetState, IReadOnlyList<BitmapSource>> _frameCache = [];
    private readonly AppLogService _logService;

    public CharacterAssetService(AppLogService logService)
    {
        _logService = logService;
        CharacterDirectoryPath = Path.Combine(
            AppContext.BaseDirectory,
            "Assets",
            "Characters",
            DefaultCharacterId);

        Config = LoadCharacterConfig();
        Dialogues = LoadDialogues();
        BuildFrameCache();
    }

    public string CharacterDirectoryPath { get; }

    public CharacterConfig Config { get; }

    public DialogueConfig Dialogues { get; }

    public IReadOnlyList<BitmapSource> GetFrames(PetState state)
    {
        return _frameCache[state];
    }

    public BitmapSource GetIdleFallback()
    {
        return _frameCache[PetState.Idle][0];
    }

    public double GetDefaultHeight()
    {
        BitmapSource frame = GetIdleFallback();
        if (frame.PixelWidth <= 0 || frame.PixelHeight <= 0)
        {
            return Config.DefaultWidth * 1.5;
        }

        return Config.DefaultWidth * frame.PixelHeight / frame.PixelWidth;
    }

    private CharacterConfig LoadCharacterConfig()
    {
        CharacterConfig defaults = CharacterConfig.CreateDefault();
        string path = Path.Combine(CharacterDirectoryPath, "character.json");

        if (!File.Exists(path))
        {
            _logService.Warning(
                $"角色配置不存在，使用内置默认值：{path}");
            return defaults;
        }

        try
        {
            string json = File.ReadAllText(path, Encoding.UTF8);
            CharacterConfig? loaded =
                JsonSerializer.Deserialize<CharacterConfig>(json, SerializerOptions);
            if (loaded is null)
            {
                throw new JsonException("角色配置内容为空。");
            }

            return NormalizeCharacterConfig(loaded, defaults);
        }
        catch (Exception exception) when (IsRecoverableAssetException(exception))
        {
            _logService.Warning(
                $"角色配置损坏，使用内置默认值：{path}",
                exception);
            return defaults;
        }
    }

    private DialogueConfig LoadDialogues()
    {
        DialogueConfig defaults = DialogueConfig.CreateDefault();
        string path = Path.Combine(CharacterDirectoryPath, "dialogues.json");

        if (!File.Exists(path))
        {
            _logService.Warning(
                $"台词配置不存在，使用内置默认值：{path}");
            return defaults;
        }

        try
        {
            string json = File.ReadAllText(path, Encoding.UTF8);
            DialogueConfig? loaded =
                JsonSerializer.Deserialize<DialogueConfig>(json, SerializerOptions);
            if (loaded is null)
            {
                throw new JsonException("台词配置内容为空。");
            }

            loaded.Startup = NormalizeLines(loaded.Startup, defaults.Startup);
            loaded.Click = NormalizeLines(loaded.Click, defaults.Click);
            loaded.Angry = NormalizeLines(loaded.Angry, defaults.Angry);
            loaded.Drag = NormalizeLines(loaded.Drag, defaults.Drag);
            loaded.Wake = NormalizeLines(loaded.Wake, defaults.Wake);
            return loaded;
        }
        catch (Exception exception) when (IsRecoverableAssetException(exception))
        {
            _logService.Warning(
                $"台词配置损坏，使用内置默认值：{path}",
                exception);
            return defaults;
        }
    }

    private CharacterConfig NormalizeCharacterConfig(
        CharacterConfig loaded,
        CharacterConfig defaults)
    {
        loaded.Id = string.IsNullOrWhiteSpace(loaded.Id)
            ? defaults.Id
            : loaded.Id.Trim();
        loaded.DisplayName = string.IsNullOrWhiteSpace(loaded.DisplayName)
            ? defaults.DisplayName
            : loaded.DisplayName.Trim();
        loaded.DefaultWidth =
            double.IsFinite(loaded.DefaultWidth) && loaded.DefaultWidth >= 64
                ? loaded.DefaultWidth
                : defaults.DefaultWidth;
        loaded.BubbleOffsetX = double.IsFinite(loaded.BubbleOffsetX)
            ? loaded.BubbleOffsetX
            : defaults.BubbleOffsetX;
        loaded.BubbleOffsetY = double.IsFinite(loaded.BubbleOffsetY)
            ? loaded.BubbleOffsetY
            : defaults.BubbleOffsetY;
        loaded.ClickCooldownMilliseconds =
            Math.Clamp(loaded.ClickCooldownMilliseconds, 0, 10_000);
        if (loaded.ClickCooldownMilliseconds == 0)
        {
            loaded.ClickCooldownMilliseconds = defaults.ClickCooldownMilliseconds;
        }

        loaded.AngryClickThreshold =
            Math.Clamp(loaded.AngryClickThreshold, 2, 20);
        loaded.AngryClickWindowMilliseconds =
            Math.Clamp(loaded.AngryClickWindowMilliseconds, 250, 30_000);

        Dictionary<string, PetAnimationConfig> normalized =
            new(StringComparer.OrdinalIgnoreCase);
        foreach (PetState state in Enum.GetValues<PetState>())
        {
            string key = state.ToConfigKey();
            PetAnimationConfig fallback = defaults.GetAnimation(state);
            PetAnimationConfig? item = null;
            loaded.Animations?.TryGetValue(key, out item);
            item ??= fallback.Clone();

            item.Directory = IsSafeRelativeDirectory(item.Directory)
                ? item.Directory.Replace('\\', '/')
                : fallback.Directory;
            item.FrameIntervalMilliseconds =
                Math.Clamp(item.FrameIntervalMilliseconds, 16, 10_000);
            if (!PetStateNames.TryParse(item.NextState, out _))
            {
                item.NextState = fallback.NextState;
            }

            normalized[key] = item;
        }

        loaded.Animations = normalized;
        return loaded;
    }

    private void BuildFrameCache()
    {
        IReadOnlyList<BitmapSource> idleFrames =
            LoadFrames(Config.GetAnimation(PetState.Idle));
        if (idleFrames.Count == 0)
        {
            idleFrames = [LoadEmergencyFallback()];
            _logService.Warning("待机动画没有可用帧，已使用紧急透明占位图。");
        }

        _frameCache[PetState.Idle] = idleFrames;
        BitmapSource idleFallback = idleFrames[0];

        foreach (PetState state in Enum.GetValues<PetState>())
        {
            if (state == PetState.Idle)
            {
                continue;
            }

            IReadOnlyList<BitmapSource> frames =
                LoadFrames(Config.GetAnimation(state));
            if (frames.Count == 0)
            {
                _logService.Warning(
                    $"{state} 动画没有可用帧，回退到待机第一帧。");
                frames = [idleFallback];
            }

            _frameCache[state] = frames;
        }
    }

    private IReadOnlyList<BitmapSource> LoadFrames(PetAnimationConfig animation)
    {
        string directory = Path.GetFullPath(
            Path.Combine(CharacterDirectoryPath, animation.Directory));
        if (!Directory.Exists(directory))
        {
            _logService.Warning($"动画目录不存在：{directory}");
            return [];
        }

        List<BitmapSource> frames = [];
        foreach (string path in Directory
                     .EnumerateFiles(directory, "*.png", SearchOption.TopDirectoryOnly)
                     .OrderBy(Path.GetFileName, StringComparer.OrdinalIgnoreCase))
        {
            try
            {
                frames.Add(LoadBitmap(path));
            }
            catch (Exception exception) when (IsRecoverableAssetException(exception))
            {
                _logService.Warning($"动画帧加载失败，已跳过：{path}", exception);
            }
        }

        return frames;
    }

    private BitmapSource LoadEmergencyFallback()
    {
        string previewPath = Path.Combine(CharacterDirectoryPath, "preview.png");
        if (File.Exists(previewPath))
        {
            try
            {
                return LoadBitmap(previewPath);
            }
            catch (Exception exception) when (IsRecoverableAssetException(exception))
            {
                _logService.Warning("角色预览图加载失败。", exception);
            }
        }

        WriteableBitmap transparent = new(
            1,
            1,
            96,
            96,
            PixelFormats.Bgra32,
            null);
        transparent.Freeze();
        return transparent;
    }

    private static BitmapSource LoadBitmap(string path)
    {
        using FileStream stream = File.Open(
            path,
            FileMode.Open,
            FileAccess.Read,
            FileShare.Read);

        BitmapImage image = new();
        image.BeginInit();
        image.CacheOption = BitmapCacheOption.OnLoad;
        image.CreateOptions = BitmapCreateOptions.PreservePixelFormat;
        image.StreamSource = stream;
        image.EndInit();
        image.Freeze();
        return image;
    }

    private static List<string> NormalizeLines(
        IEnumerable<string>? lines,
        IEnumerable<string> fallback)
    {
        List<string> result = lines?
            .Where(line => !string.IsNullOrWhiteSpace(line))
            .Select(line => line.Trim())
            .Distinct(StringComparer.Ordinal)
            .ToList() ?? [];
        return result.Count > 0 ? result : [.. fallback];
    }

    private static bool IsSafeRelativeDirectory(string? directory)
    {
        return !string.IsNullOrWhiteSpace(directory)
               && !Path.IsPathRooted(directory)
               && !directory.Split('/', '\\').Contains("..", StringComparer.Ordinal);
    }

    private static bool IsRecoverableAssetException(Exception exception)
    {
        return exception is IOException
            or UnauthorizedAccessException
            or SecurityException
            or JsonException
            or NotSupportedException
            or FormatException
            or ArgumentException
            or InvalidOperationException
            or System.Runtime.InteropServices.COMException;
    }
}

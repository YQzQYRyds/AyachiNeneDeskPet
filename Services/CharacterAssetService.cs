using System.IO;
using System.Windows.Media.Imaging;

namespace AyachiNeneDeskPet.Services;

public sealed class CharacterAssetService
{
    private static readonly string[] RelativeImagePathParts =
    [
        "Assets",
        "Characters",
        "Default",
        "idle.png"
    ];

    public string ImagePath { get; } =
        Path.Combine([AppContext.BaseDirectory, .. RelativeImagePathParts]);

    public BitmapImage LoadIdleImage()
    {
        if (!File.Exists(ImagePath))
        {
            throw new FileNotFoundException(
                $"找不到绫地宁宁角色图片：{ImagePath}",
                ImagePath);
        }

        using FileStream imageStream = File.Open(
            ImagePath,
            FileMode.Open,
            FileAccess.Read,
            FileShare.Read);

        BitmapImage image = new();
        image.BeginInit();
        image.CacheOption = BitmapCacheOption.OnLoad;
        image.CreateOptions = BitmapCreateOptions.PreservePixelFormat;
        image.StreamSource = imageStream;
        image.EndInit();
        image.Freeze();

        return image;
    }
}

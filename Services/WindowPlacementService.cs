using System.Windows;
using AyachiNeneDeskPet.Models;
using Point = System.Windows.Point;
using Size = System.Windows.Size;

namespace AyachiNeneDeskPet.Services;

public sealed class WindowPlacementService
{
    private const double DefaultMargin = 24;
    private const double MinimumVisibleLength = 32;

    public Point GetInitialPosition(PetSettings settings, Size windowSize)
    {
        if (settings.HasSavedPosition)
        {
            Point savedPosition = new(settings.Left, settings.Top);
            if (IsUsable(savedPosition, windowSize))
            {
                return Constrain(savedPosition, windowSize);
            }
        }

        return GetDefaultPosition(windowSize);
    }

    public Point GetDefaultPosition(Size windowSize)
    {
        Rect workArea = SystemParameters.WorkArea;
        return new Point(
            workArea.Right - windowSize.Width - DefaultMargin,
            workArea.Bottom - windowSize.Height - DefaultMargin);
    }

    public Point Constrain(Point desiredPosition, Size windowSize)
    {
        Rect desktopBounds = GetVirtualDesktopBounds();
        double visibleWidth = Math.Min(MinimumVisibleLength, windowSize.Width);
        double visibleHeight = Math.Min(MinimumVisibleLength, windowSize.Height);

        double minimumLeft = desktopBounds.Left - windowSize.Width + visibleWidth;
        double maximumLeft = desktopBounds.Right - visibleWidth;
        double minimumTop = desktopBounds.Top - windowSize.Height + visibleHeight;
        double maximumTop = desktopBounds.Bottom - visibleHeight;

        return new Point(
            Math.Clamp(desiredPosition.X, minimumLeft, maximumLeft),
            Math.Clamp(desiredPosition.Y, minimumTop, maximumTop));
    }

    public double GetAutomaticScaleFactor(Size baseSize)
    {
        Rect workArea = SystemParameters.WorkArea;
        double availableWidth = Math.Max(1, workArea.Width - (DefaultMargin * 2));
        double availableHeight = Math.Max(1, workArea.Height - (DefaultMargin * 2));

        return Math.Min(
            1.0,
            Math.Min(
                availableWidth / baseSize.Width,
                availableHeight / baseSize.Height));
    }

    private static bool IsUsable(Point position, Size windowSize)
    {
        Rect windowBounds = new(position, windowSize);
        Rect visibleBounds = Rect.Intersect(windowBounds, GetVirtualDesktopBounds());

        double requiredWidth = Math.Min(MinimumVisibleLength, windowSize.Width);
        double requiredHeight = Math.Min(MinimumVisibleLength, windowSize.Height);

        return !visibleBounds.IsEmpty
               && visibleBounds.Width >= requiredWidth
               && visibleBounds.Height >= requiredHeight;
    }

    private static Rect GetVirtualDesktopBounds()
    {
        return new Rect(
            SystemParameters.VirtualScreenLeft,
            SystemParameters.VirtualScreenTop,
            SystemParameters.VirtualScreenWidth,
            SystemParameters.VirtualScreenHeight);
    }
}

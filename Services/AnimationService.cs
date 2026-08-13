using System.Windows.Threading;
using AyachiNeneDeskPet.Models;
using WpfImage = System.Windows.Controls.Image;

namespace AyachiNeneDeskPet.Services;

public sealed class AnimationCompletedEventArgs : EventArgs
{
    public AnimationCompletedEventArgs(PetState state, string nextState)
    {
        State = state;
        NextState = nextState;
    }

    public PetState State { get; }

    public string NextState { get; }
}

public sealed class AnimationService : IDisposable
{
    private readonly CharacterAssetService _assetService;
    private readonly WpfImage _image;
    private readonly AppLogService _logService;
    private readonly Dispatcher _dispatcher;
    private readonly DispatcherTimer _frameTimer;
    private IReadOnlyList<System.Windows.Media.Imaging.BitmapSource> _frames = [];
    private PetAnimationConfig? _animation;
    private PetState _state;
    private int _frameIndex;
    private bool _isDisposed;
    private bool _isPaused;

    public AnimationService(
        WpfImage image,
        CharacterAssetService assetService,
        AppLogService logService)
    {
        _image = image;
        _assetService = assetService;
        _logService = logService;
        _dispatcher = image.Dispatcher;
        _frameTimer = new DispatcherTimer(
            DispatcherPriority.Render,
            _dispatcher);
        _frameTimer.Tick += FrameTimer_Tick;
    }

    public event EventHandler<AnimationCompletedEventArgs>? AnimationCompleted;

    public PetState CurrentState => _state;

    public void Play(PetState state)
    {
        _dispatcher.VerifyAccess();
        ObjectDisposedException.ThrowIf(_isDisposed, this);

        _frameTimer.Stop();
        _state = state;
        _animation = _assetService.Config.GetAnimation(state);
        _frames = _assetService.GetFrames(state);
        _frameIndex = 0;
        SetFrame(_frames[0]);

        _frameTimer.Interval =
            TimeSpan.FromMilliseconds(_animation.FrameIntervalMilliseconds);
        if (!_isPaused)
        {
            _frameTimer.Start();
        }
    }

    public void SetPaused(bool isPaused)
    {
        _dispatcher.VerifyAccess();
        if (_isDisposed || _isPaused == isPaused)
        {
            return;
        }

        _isPaused = isPaused;
        if (isPaused)
        {
            _frameTimer.Stop();
        }
        else if (_animation is not null)
        {
            _frameTimer.Start();
        }
    }

    public void Dispose()
    {
        if (_isDisposed)
        {
            return;
        }

        _dispatcher.VerifyAccess();
        _isDisposed = true;
        _frameTimer.Stop();
        _frameTimer.Tick -= FrameTimer_Tick;
        AnimationCompleted = null;
        _frames = [];
        _animation = null;
        GC.SuppressFinalize(this);
    }

    private void FrameTimer_Tick(object? sender, EventArgs e)
    {
        if (_isDisposed || _isPaused || _animation is null || _frames.Count == 0)
        {
            _frameTimer.Stop();
            return;
        }

        int nextFrameIndex = _frameIndex + 1;
        if (nextFrameIndex < _frames.Count)
        {
            _frameIndex = nextFrameIndex;
            SetFrame(_frames[_frameIndex]);
            return;
        }

        if (_animation.Loop)
        {
            _frameIndex = 0;
            SetFrame(_frames[0]);
            return;
        }

        _frameTimer.Stop();
        AnimationCompleted?.Invoke(
            this,
            new AnimationCompletedEventArgs(_state, _animation.NextState));
    }

    private void SetFrame(System.Windows.Media.Imaging.BitmapSource frame)
    {
        try
        {
            _image.Source = frame;
        }
        catch (Exception exception) when (
            exception is InvalidOperationException or ArgumentException)
        {
            _logService.Warning(
                $"{_state} 动画帧显示失败，回退到待机第一帧。",
                exception);
            _image.Source = _assetService.GetIdleFallback();
        }
    }
}

using System.Windows.Threading;
using AyachiNeneDeskPet.Models;

namespace AyachiNeneDeskPet.Services;

public sealed class PetStateMachine : IDisposable
{
    private const int MinimumBlinkDelayMilliseconds = 4_000;
    private const int MaximumBlinkDelayMilliseconds = 9_000;

    private static readonly IReadOnlyDictionary<PetState, int> Priorities =
        new Dictionary<PetState, int>
        {
            [PetState.Idle] = 0,
            [PetState.Blink] = 1,
            [PetState.Sleep] = 2,
            [PetState.Angry] = 3,
            [PetState.Touch] = 4,
            [PetState.Wake] = 5,
            [PetState.Drag] = 6
        };

    private readonly AnimationService _animationService;
    private readonly Dispatcher _dispatcher;
    private CancellationTokenSource? _blinkCancellation;
    private bool _isDisposed;
    private bool _isPaused;

    public PetStateMachine(AnimationService animationService, Dispatcher dispatcher)
    {
        _animationService = animationService;
        _dispatcher = dispatcher;
        _animationService.AnimationCompleted += AnimationService_AnimationCompleted;
    }

    public event EventHandler<PetState>? StateChanged;

    public PetState CurrentState { get; private set; } = PetState.Idle;

    public void Start()
    {
        Transition(PetState.Idle, force: true);
    }

    public bool RequestState(PetState state, bool force = false)
    {
        _dispatcher.VerifyAccess();
        if (_isDisposed || _isPaused)
        {
            return false;
        }

        if (!force && Priorities[state] < Priorities[CurrentState])
        {
            return false;
        }

        Transition(state, force: true);
        return true;
    }

    public void SetPaused(bool isPaused)
    {
        _dispatcher.VerifyAccess();
        if (_isDisposed || _isPaused == isPaused)
        {
            return;
        }

        _isPaused = isPaused;
        CancelBlink();
        _animationService.SetPaused(isPaused);
        if (!isPaused)
        {
            Transition(PetState.Wake, force: true);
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
        CancelBlink();
        _animationService.AnimationCompleted -= AnimationService_AnimationCompleted;
        StateChanged = null;
        GC.SuppressFinalize(this);
    }

    private void Transition(PetState state, bool force)
    {
        if (!force || _isDisposed)
        {
            return;
        }

        CancelBlink();
        CurrentState = state;
        _animationService.Play(state);
        StateChanged?.Invoke(this, state);

        if (state == PetState.Idle && !_isPaused)
        {
            ScheduleBlink();
        }
    }

    private void AnimationService_AnimationCompleted(
        object? sender,
        AnimationCompletedEventArgs e)
    {
        if (_isDisposed || _isPaused || e.State != CurrentState)
        {
            return;
        }

        PetState nextState = PetStateNames.TryParse(e.NextState, out PetState parsed)
            ? parsed
            : PetState.Idle;
        Transition(nextState, force: true);
    }

    private void ScheduleBlink()
    {
        CancelBlink();
        _blinkCancellation = new CancellationTokenSource();
        _ = RunBlinkDelayAsync(_blinkCancellation.Token);
    }

    private async Task RunBlinkDelayAsync(CancellationToken cancellationToken)
    {
        try
        {
            int delay = Random.Shared.Next(
                MinimumBlinkDelayMilliseconds,
                MaximumBlinkDelayMilliseconds + 1);
            await Task.Delay(delay, cancellationToken);
            await _dispatcher.InvokeAsync(
                () =>
                {
                    if (!_isDisposed
                        && !_isPaused
                        && CurrentState == PetState.Idle)
                    {
                        RequestState(PetState.Blink);
                    }
                },
                DispatcherPriority.Normal,
                cancellationToken);
        }
        catch (OperationCanceledException)
        {
            // State changes and shutdown cancel the one pending blink delay.
        }
    }

    private void CancelBlink()
    {
        CancellationTokenSource? cancellation = _blinkCancellation;
        _blinkCancellation = null;
        if (cancellation is null)
        {
            return;
        }

        cancellation.Cancel();
        cancellation.Dispose();
    }
}

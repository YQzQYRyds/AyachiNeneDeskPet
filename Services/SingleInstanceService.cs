using System.IO;
using System.IO.Pipes;

namespace AyachiNeneDeskPet.Services;

public sealed class SingleInstanceService : IDisposable
{
    private const string MutexName = @"Local\AyachiNeneDeskPet.SingleInstance";
    private const string PipeName = "AyachiNeneDeskPet.SingleInstance";

    private readonly AppLogService _logService;
    private CancellationTokenSource? _listenerCancellation;
    private Task? _listenerTask;
    private Mutex? _mutex;
    private bool _ownsMutex;

    public SingleInstanceService(AppLogService logService)
    {
        _logService = logService;
    }

    public bool TryAcquirePrimaryInstance()
    {
        _mutex = new Mutex(
            initiallyOwned: true,
            MutexName,
            out bool createdNew);
        _ownsMutex = createdNew;

        if (!createdNew)
        {
            _mutex.Dispose();
            _mutex = null;
        }

        return createdNew;
    }

    public void StartListening(Action activationAction)
    {
        if (!_ownsMutex || _listenerTask is not null)
        {
            return;
        }

        _listenerCancellation = new CancellationTokenSource();
        CancellationToken cancellationToken = _listenerCancellation.Token;
        _listenerTask = Task.Run(
            () => ListenAsync(activationAction, cancellationToken),
            cancellationToken);
    }

    public async Task<bool> NotifyPrimaryInstanceAsync()
    {
        try
        {
            using NamedPipeClientStream client = new(
                ".",
                PipeName,
                PipeDirection.Out,
                PipeOptions.Asynchronous);
            using CancellationTokenSource timeout = new(TimeSpan.FromSeconds(2));
            await client.ConnectAsync(timeout.Token);
            await client.WriteAsync(new byte[] { 1 }, timeout.Token);
            await client.FlushAsync(timeout.Token);
            return true;
        }
        catch (Exception exception) when (
            exception is IOException
                or OperationCanceledException
                or UnauthorizedAccessException)
        {
            _logService.Error("无法通知现有桌宠实例。", exception);
            return false;
        }
    }

    public void Dispose()
    {
        _listenerCancellation?.Cancel();

        if (_ownsMutex && _mutex is not null)
        {
            try
            {
                _mutex.ReleaseMutex();
            }
            catch (ApplicationException)
            {
                // The process is already exiting and no longer owns the mutex.
            }
        }

        _mutex?.Dispose();
        _listenerCancellation?.Dispose();
        _ownsMutex = false;
        GC.SuppressFinalize(this);
    }

    private async Task ListenAsync(
        Action activationAction,
        CancellationToken cancellationToken)
    {
        while (!cancellationToken.IsCancellationRequested)
        {
            try
            {
                await using NamedPipeServerStream server = new(
                    PipeName,
                    PipeDirection.In,
                    1,
                    PipeTransmissionMode.Byte,
                    PipeOptions.Asynchronous);
                await server.WaitForConnectionAsync(cancellationToken);

                byte[] buffer = new byte[1];
                int bytesRead = await server.ReadAsync(buffer, cancellationToken);
                if (bytesRead > 0)
                {
                    activationAction();
                }
            }
            catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
            {
                break;
            }
            catch (Exception exception) when (
                exception is IOException or UnauthorizedAccessException)
            {
                _logService.Error("单实例通知监听失败。", exception);
            }
        }
    }
}

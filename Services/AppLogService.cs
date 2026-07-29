using System.Diagnostics;
using System.IO;
using System.Text;

namespace AyachiNeneDeskPet.Services;

public sealed class AppLogService
{
    private readonly object _syncRoot = new();

    public AppLogService(string settingsDirectoryPath)
    {
        LogFilePath = Path.Combine(settingsDirectoryPath, "app.log");
    }

    public string LogFilePath { get; }

    public void Error(string message, Exception? exception = null)
    {
        string details = exception is null
            ? message
            : $"{message} {exception}";
        Trace.TraceError(details);

        try
        {
            lock (_syncRoot)
            {
                string? directory = Path.GetDirectoryName(LogFilePath);
                if (!string.IsNullOrWhiteSpace(directory))
                {
                    Directory.CreateDirectory(directory);
                }

                File.AppendAllText(
                    LogFilePath,
                    $"[{DateTimeOffset.Now:O}] ERROR {details}{Environment.NewLine}",
                    new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
            }
        }
        catch (Exception logException) when (
            logException is IOException
                or UnauthorizedAccessException
                or NotSupportedException)
        {
            Trace.TraceError($"无法写入日志：{logException}");
        }
    }
}

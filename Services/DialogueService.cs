using AyachiNeneDeskPet.Models;

namespace AyachiNeneDeskPet.Services;

public sealed class DialogueService
{
    private readonly DialogueConfig _dialogues;
    private readonly Dictionary<string, string> _lastLines =
        new(StringComparer.OrdinalIgnoreCase);

    public DialogueService(DialogueConfig dialogues)
    {
        _dialogues = dialogues;
    }

    public string? Choose(string category)
    {
        IReadOnlyList<string> lines = _dialogues.GetLines(category);
        if (lines.Count == 0)
        {
            return null;
        }

        _lastLines.TryGetValue(category, out string? previous);
        List<string> candidates = lines.Count > 1
            ? lines.Where(line => !string.Equals(
                    line,
                    previous,
                    StringComparison.Ordinal))
                .ToList()
            : [.. lines];
        string selected = candidates[Random.Shared.Next(candidates.Count)];
        _lastLines[category] = selected;
        return selected;
    }
}

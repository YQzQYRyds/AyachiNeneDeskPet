namespace AyachiNeneDeskPet.Models;

public enum PetState
{
    Idle,
    Blink,
    Touch,
    Angry,
    Drag,
    Sleep,
    Wake
}

public static class PetStateNames
{
    public static string ToConfigKey(this PetState state)
    {
        return state.ToString().ToLowerInvariant();
    }

    public static bool TryParse(string? value, out PetState state)
    {
        return Enum.TryParse(value, ignoreCase: true, out state)
               && Enum.IsDefined(state);
    }
}

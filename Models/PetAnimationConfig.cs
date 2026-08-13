namespace AyachiNeneDeskPet.Models;

public sealed class PetAnimationConfig
{
    public string Directory { get; set; } = string.Empty;

    public int FrameIntervalMilliseconds { get; set; } = 120;

    public bool Loop { get; set; }

    public string NextState { get; set; } = "Idle";

    public PetAnimationConfig Clone()
    {
        return new PetAnimationConfig
        {
            Directory = Directory,
            FrameIntervalMilliseconds = FrameIntervalMilliseconds,
            Loop = Loop,
            NextState = NextState
        };
    }
}

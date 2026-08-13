namespace AyachiNeneDeskPet.Models;

public sealed class CharacterConfig
{
    public string Id { get; set; } = "AyachiNene";

    public string DisplayName { get; set; } = "绫地宁宁";

    public double DefaultWidth { get; set; } = 320;

    public double BubbleOffsetX { get; set; }

    public double BubbleOffsetY { get; set; } = 24;

    public int ClickCooldownMilliseconds { get; set; } = 350;

    public int AngryClickThreshold { get; set; } = 4;

    public int AngryClickWindowMilliseconds { get; set; } = 1600;

    public Dictionary<string, PetAnimationConfig> Animations { get; set; } =
        new(StringComparer.OrdinalIgnoreCase);

    public PetAnimationConfig GetAnimation(PetState state)
    {
        return Animations[state.ToConfigKey()];
    }

    public static CharacterConfig CreateDefault()
    {
        CharacterConfig config = new();
        foreach (PetState state in Enum.GetValues<PetState>())
        {
            bool loop = state is PetState.Idle or PetState.Drag or PetState.Sleep;
            int interval = state switch
            {
                PetState.Idle => 180,
                PetState.Blink => 90,
                PetState.Touch => 110,
                PetState.Angry => 120,
                PetState.Drag => 140,
                PetState.Sleep => 240,
                PetState.Wake => 120,
                _ => 120
            };

            config.Animations[state.ToConfigKey()] = new PetAnimationConfig
            {
                Directory = $"animations/{state.ToConfigKey()}",
                FrameIntervalMilliseconds = interval,
                Loop = loop,
                NextState = state is PetState.Drag or PetState.Sleep
                    ? state.ToString()
                    : PetState.Idle.ToString()
            };
        }

        return config;
    }
}

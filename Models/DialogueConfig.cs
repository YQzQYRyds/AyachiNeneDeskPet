namespace AyachiNeneDeskPet.Models;

public sealed class DialogueConfig
{
    public List<string> Startup { get; set; } = [];

    public List<string> Click { get; set; } = [];

    public List<string> Angry { get; set; } = [];

    public List<string> Drag { get; set; } = [];

    public List<string> Wake { get; set; } = [];

    public IReadOnlyList<string> GetLines(string category)
    {
        return category.ToLowerInvariant() switch
        {
            "startup" => Startup,
            "click" => Click,
            "angry" => Angry,
            "drag" => Drag,
            "wake" => Wake,
            _ => []
        };
    }

    public static DialogueConfig CreateDefault()
    {
        return new DialogueConfig
        {
            Startup =
            [
                "早上好，今天也请多关照。",
                "你终于来啦。"
            ],
            Click =
            [
                "怎么了？",
                "突然戳我做什么……",
                "是在叫我吗？"
            ],
            Angry =
            [
                "不要一直戳啦！",
                "再这样我真的要生气了。"
            ],
            Drag =
            [
                "等、等一下！",
                "你要把我带到哪里去？"
            ],
            Wake =
            [
                "唔……已经到时间了吗？",
                "我刚才睡着了吗？"
            ]
        };
    }
}

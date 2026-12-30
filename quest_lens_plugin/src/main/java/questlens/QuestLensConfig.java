package questlens;

import net.runelite.client.config.Config;
import net.runelite.client.config.ConfigGroup;
import net.runelite.client.config.ConfigItem;
import net.runelite.client.config.Range;

@ConfigGroup("quest-lens")
public interface QuestLensConfig extends Config
{
    @ConfigItem(keyName = "radius", name = "Scene radius (tiles)",
        description = "Observe all object slots in this square on the current plane", position = 1)
    @Range(min = 6, max = 40)
    default int radius() { return 24; }

    @ConfigItem(keyName = "intervalMs", name = "Snapshot interval (ms)",
        description = "Read-only client snapshot cadence", position = 2)
    @Range(min = 100, max = 2000)
    default int intervalMs() { return 250; }

    @ConfigItem(keyName = "dialogueGroups", name = "Dialogue widget groups",
        description = "Comma-separated visible dialogue group IDs. Empty disables text export.", position = 3)
    default String dialogueGroups() { return "231,217,219,193"; }

    @ConfigItem(keyName = "varbitIds", name = "Observed varbit IDs",
        description = "Optional comma-separated quest state IDs from a reviewed reference", position = 4)
    default String varbitIds() { return ""; }
}

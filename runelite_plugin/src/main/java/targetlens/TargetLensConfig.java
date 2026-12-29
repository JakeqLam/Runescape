package targetlens;

import java.io.File;
import net.runelite.client.config.Config;
import net.runelite.client.config.ConfigGroup;
import net.runelite.client.config.ConfigItem;
import net.runelite.client.config.Range;

@ConfigGroup("target-lens")
public interface TargetLensConfig extends Config
{
	@ConfigItem(
		keyName = "showEnemies",
		name = "Show enemies (Attack)",
		description = "Highlight and export attackable NPCs (goblins, spiders, ...)",
		position = 1
	)
	default boolean showEnemies()
	{
		return true;
	}

	@ConfigItem(
		keyName = "showTrees",
		name = "Show choppable trees",
		description = "Highlight and export choppable trees only (dead trees and stumps are ignored)",
		position = 2
	)
	default boolean showTrees()
	{
		return true;
	}

	@ConfigItem(
		keyName = "showFishingSpots",
		name = "Show fishing spots",
		description = "Highlight and export fishing spot NPCs",
		position = 3
	)
	default boolean showFishingSpots()
	{
		return true;
	}

	@ConfigItem(
		keyName = "showBanks",
		name = "Show bankers / banks",
		description = "Highlight and export bankers and bank booths/chests",
		position = 4
	)
	default boolean showBanks()
	{
		return true;
	}

	@ConfigItem(
		keyName = "showDrops",
		name = "Show ground items / drops",
		description = "Highlight and export ground items and drops",
		position = 5
	)
	default boolean showGroundItems()
	{
		return true;
	}

	@ConfigItem(
		keyName = "showOverlay",
		name = "Draw target boxes",
		description = "Draw boxes and labels for the enabled categories",
		position = 6
	)
	default boolean showOverlay()
	{
		return true;
	}

	@ConfigItem(
		keyName = "questLens",
		name = "Quest Lens",
		description = "Export nearby generic NPCs and quest objects separately without changing combat targets or overlays",
		position = 12
	)
	default boolean questLens()
	{
		return false;
	}

	// Advanced settings are hidden from the sidebar to keep it clean; they keep
	// their defaults (and can still be edited manually in the RuneLite config
	// file if ever needed).

	@ConfigItem(
		keyName = "maxDistance",
		name = "Max distance (tiles)",
		description = "Only export targets within this many tiles of the player",
		position = 7,
		hidden = true
	)
	@Range(min = 1, max = 50)
	default int maxDistance()
	{
		return 20;
	}

	@ConfigItem(
		keyName = "names",
		name = "NPC names (comma separated)",
		description = "Optional NPC name filter. Blank = all selected NPC categories.",
		position = 8,
		hidden = true
	)
	default String names()
	{
		return "";
	}

	@ConfigItem(
		keyName = "objectNames",
		name = "Object names (comma separated)",
		description = "Optional object name filter. Blank = all selected object categories.",
		position = 9,
		hidden = true
	)
	default String objectNames()
	{
		return "";
	}

	@ConfigItem(
		keyName = "outputPath",
		name = "JSON output file",
		description = "Where the target snapshots are written",
		position = 10,
		hidden = true
	)
	default String outputPath()
	{
		return System.getProperty("user.home") + File.separator + ".runelite"
			+ File.separator + "target-lens.json";
	}

	@ConfigItem(
		keyName = "writeIntervalMs",
		name = "Write interval (ms)",
		description = "How often the JSON snapshot is refreshed",
		position = 11,
		hidden = true
	)
	@Range(min = 20, max = 1000)
	default int writeIntervalMs()
	{
		return 50;
	}
}

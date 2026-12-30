package targetlens;

import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.Graphics2D;
import net.runelite.client.ui.overlay.Overlay;
import net.runelite.client.ui.overlay.OverlayLayer;
import net.runelite.client.ui.overlay.OverlayPosition;

/**
 * Draws a thin box and label for exported NPCs, objects and ground items so
 * the player can see exactly what the plugin considers a target.
 */
final class TargetLensOverlay extends Overlay
{
	private static final Color NPC_COLOR = new Color(0, 235, 255, 200);
	private static final Color NPC_TARGETING_COLOR = new Color(255, 120, 60, 220);
	private static final Color FISHING_COLOR = new Color(80, 170, 255, 220);
	private static final Color BANK_COLOR = new Color(255, 190, 70, 220);
	private static final Color OTHER_NPC_COLOR = new Color(190, 205, 205, 200);
	private static final Color TREE_COLOR = new Color(90, 235, 110, 220);
	private static final Color OBJECT_COLOR = new Color(180, 215, 180, 190);
	private static final Color ITEM_COLOR = new Color(255, 220, 70, 230);
	// Unreachable entries are shown in magenta with an X (never cyan/orange
	//: with a +), so the bot's lens-box OCR ignores them while the player can
	//: still see what was filtered out.
	private static final Color UNREACHABLE_COLOR = new Color(225, 70, 220, 210);

	private final TargetLensPlugin plugin;
	private final TargetLensConfig config;

	TargetLensOverlay(TargetLensPlugin plugin, TargetLensConfig config)
	{
		this.plugin = plugin;
		this.config = config;
		setPosition(OverlayPosition.DYNAMIC);
		setLayer(OverlayLayer.ABOVE_SCENE);
	}

	@Override
	public Dimension render(Graphics2D graphics)
	{
		if (!config.showOverlay())
		{
			return null;
		}
		TargetLensPlugin.Snapshot snapshot = plugin.getSnapshot();
		if (snapshot == null)
		{
			return null;
		}
		graphics.setStroke(new BasicStroke(1.4f));
		for (TargetLensPlugin.Target target : snapshot.targets)
		{
			if ("fishing".equals(target.category) && !config.showFishingSpots())
			{
				continue;
			}
			if (target.hullW <= 0 || target.hullH <= 0)
			{
				continue;
			}
			Color color = target.reachable ? npcColor(target) : UNREACHABLE_COLOR;
			drawBox(graphics, color, target.hullX, target.hullY, target.hullW, target.hullH);
			if (target.reachable)
			{
				drawCross(graphics, color, target.hitX, target.hitY);
			}
			else
			{
				drawUnreachableX(graphics, color, target.hitX, target.hitY);
			}
			drawLabel(graphics, color, target.hullX, target.hullY,
				target.name + " " + target.distance + "t"
					+ (target.reachable ? "" : " unreachable"));
		}
		for (TargetLensPlugin.LensObject object : snapshot.objects)
		{
			if ("tree".equals(object.category) && !config.showTrees())
			{
				continue;
			}
			Color color = object.reachable ? objectColor(object) : UNREACHABLE_COLOR;
			String label = object.name + " " + object.distance + "t"
				+ (object.reachable ? "" : " unreachable");
			if (object.hullW > 0 && object.hullH > 0)
			{
				drawBox(graphics, color, object.hullX, object.hullY, object.hullW, object.hullH);
				drawLabel(graphics, color, object.hullX, object.hullY, label);
			}
			else if (object.hasHit)
			{
				drawBox(graphics, color, object.hitX - 10, object.hitY - 10, 20, 20);
				drawLabel(graphics, color, object.hitX - 10, object.hitY - 10, label);
			}
			if (object.hasHit)
			{
				if (object.reachable)
				{
					drawCross(graphics, color, object.hitX, object.hitY);
				}
				else
				{
					drawUnreachableX(graphics, color, object.hitX, object.hitY);
				}
			}
		}
		for (TargetLensPlugin.LensItem item : snapshot.items)
		{
			Color color = !item.reachable ? UNREACHABLE_COLOR
				: item.ownership == 1 ? ITEM_COLOR : new Color(230, 180, 60, 200);
			String label = item.name + (item.quantity > 1 ? " x" + item.quantity : "")
				+ " " + item.distance + "t" + (item.reachable ? "" : " unreachable");
			if (item.hasHit)
			{
				int bx = item.hitX - 11;
				int by = item.hitY - 9;
				drawBox(graphics, color, bx, by, 22, 18);
				if (item.reachable)
				{
					drawCross(graphics, color, item.hitX, item.hitY);
				}
				else
				{
					drawUnreachableX(graphics, color, item.hitX, item.hitY);
				}
				drawLabel(graphics, color, bx, by, label);
			}
		}
		return null;
	}

	private static Color npcColor(TargetLensPlugin.Target target)
	{
		switch (target.category)
		{
			case "fishing":
				return FISHING_COLOR;
			case "bank":
				return BANK_COLOR;
			case "npc":
				return OTHER_NPC_COLOR;
			default:
				return target.targetingMe ? NPC_TARGETING_COLOR : NPC_COLOR;
		}
	}

	private static Color objectColor(TargetLensPlugin.LensObject object)
	{
		switch (object.category)
		{
			case "tree":
				return TREE_COLOR;
			case "bank":
				return BANK_COLOR;
			default:
				return OBJECT_COLOR;
		}
	}

	private static void drawBox(Graphics2D graphics, Color color, int x, int y, int width, int height)
	{
		graphics.setColor(color);
		graphics.drawRect(Math.max(0, x), Math.max(0, y), width, height);
	}

	private static void drawCross(Graphics2D graphics, Color color, int x, int y)
	{
		graphics.setColor(color);
		graphics.drawLine(x - 3, y, x + 3, y);
		graphics.drawLine(x, y - 3, x, y + 3);
	}

	private static void drawUnreachableX(Graphics2D graphics, Color color, int x, int y)
	{
		graphics.setColor(color);
		graphics.drawLine(x - 3, y - 3, x + 3, y + 3);
		graphics.drawLine(x - 3, y + 3, x + 3, y - 3);
	}

	private static void drawLabel(Graphics2D graphics, Color color, int x, int y, String label)
	{
		graphics.setColor(Color.BLACK);
		graphics.drawString(label, x + 1, y - 3);
		graphics.setColor(color);
		graphics.drawString(label, x, y - 4);
	}
}

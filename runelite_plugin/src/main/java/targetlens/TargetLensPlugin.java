package targetlens;

import com.google.inject.Provides;
import java.awt.Canvas;
import java.awt.Polygon;
import java.awt.Rectangle;
import java.awt.Shape;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.EnumSet;
import java.util.HashMap;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import javax.inject.Inject;
import net.runelite.api.Actor;
import net.runelite.api.Client;
import net.runelite.api.DecorativeObject;
import net.runelite.api.EntityOps;
import net.runelite.api.GameObject;
import net.runelite.api.GameState;
import net.runelite.api.GroundObject;
import net.runelite.api.IndexedObjectSet;
import net.runelite.api.InventoryID;
import net.runelite.api.Item;
import net.runelite.api.ItemComposition;
import net.runelite.api.ItemContainer;
import net.runelite.api.Menu;
import net.runelite.api.MenuEntry;
import net.runelite.api.NPC;
import net.runelite.api.NPCComposition;
import net.runelite.api.ObjectComposition;
import net.runelite.api.Perspective;
import net.runelite.api.Player;
import net.runelite.api.Scene;
import net.runelite.api.Skill;
import net.runelite.api.Tile;
import net.runelite.api.TileItem;
import net.runelite.api.TileObject;
import net.runelite.api.WallObject;
import net.runelite.api.WorldView;
import net.runelite.api.coords.LocalPoint;
import net.runelite.api.coords.WorldPoint;
import net.runelite.api.events.ClientTick;
import net.runelite.api.widgets.Widget;
import net.runelite.api.widgets.WidgetInfo;
import net.runelite.client.config.ConfigManager;
import net.runelite.client.eventbus.Subscribe;
import net.runelite.client.game.WorldService;
import net.runelite.client.plugins.Plugin;
import net.runelite.client.plugins.PluginDescriptor;
import net.runelite.client.ui.overlay.OverlayManager;
import net.runelite.http.api.worlds.WorldResult;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Read-only helper plugin that highlights nearby targets and exports their screen positions.
 *
 * <p>Every client tick/render it snapshots the local player, nearby NPCs (monsters,
 * fishing spots, bankers, ...), interactable objects (trees, bank booths, ...) and
 * ground items/drops from the RuneLite API with their screen-space click boxes and
 * writes a small JSON file (~20 Hz). External tools and the optional overlay use it;
 * it never clicks, moves the mouse, sends keys or otherwise interacts with the game.
 */
@PluginDescriptor(
	name = "Target Lens",
	description = "Highlights nearby NPCs, objects and ground items and writes their screen boxes and click points to a JSON file",
	tags = {"npc", "target", "object", "item", "overlay", "highlight", "data"},
	enabledByDefault = true,
	developerPlugin = true
)
public class TargetLensPlugin extends Plugin
{
	private static final Logger log = LoggerFactory.getLogger(TargetLensPlugin.class);
	private static final int MAX_TARGETS = 64;
	private static final int MAX_OBJECTS = 160;
	private static final int MAX_ITEMS = 128;
	private static final int MAX_SCAN_RADIUS = 22;
	// Questing feed: generic talkable NPCs and interactable objects (bookcases,
	// levers, ladders, stairs, ranges, anvils, bushes, ...) are exported in
	// separate quest_npcs/quest_objects arrays for the Questing bot even when
	// their overlay checkbox category is off.  The overlay does not draw them.
	private static final int MAX_QUEST_NPCS = 96;
	private static final int MAX_QUEST_OBJECTS = 128;
	private static final int QUEST_RADIUS = 22;
	// Read-only chatbox/dialogue widget export for the Questing bot (exact
	// option/continue text and click bounds; no pixel heuristics needed).
	private static final int MAX_WIDGETS = 180;
	private static final long WIDGET_REFRESH_NS = 200_000_000L;
	// Choppable trees are always exported for the woodcutting bot up to this
	// radius (the overlay checkbox only hides their boxes); the bot applies
	// its own user-configured search radius.
	private static final int TREE_OBJECT_RADIUS = 40;
	// Gates/doors are navigation metadata for the walker; export them further
	// than regular objects so a closed gate is known before the player is
	// already pressed against the fence.
	private static final int NAV_OBJECT_RADIUS = 40;
	private static final long LOG_THROTTLE_NS = 30_000_000_000L;
	// Capture NPCs at 20 Hz.  Objects/items and reachability change much less
	// often and are cached so the client thread is not scanning the whole scene
	// 50 times per second.
	private static final long SAMPLE_INTERVAL_NS = 50_000_000L;
	private static final long OBJECT_REFRESH_NS = 250_000_000L;
	private static final long ITEM_REFRESH_NS = 250_000_000L;
	private static final long REACH_REFRESH_NS = 1_000_000_000L;
	// Skills change much less often than movement; sample at ~1 Hz so the
	// client thread cost stays negligible and expose the observation time.
	private static final long SKILL_REFRESH_NS = 1_000_000_000L;
	// RuneLite's official world list (same metadata as the World Switcher)
	// refreshes player counts at its own cadence; we re-read it slowly in the
	// background so the client thread only copies the cached safe id list.
	private static final long WORLD_METADATA_REFRESH_MS = 30_000L;
	private static final Set<String> UNSAFE_WORLD_ACTIVITY_WORDS = Set.of(
		"members", "wilderness", "pvp", "bounty", "deadman", "total level",
		"skill total", "speedrun", "high risk", "last man", "lms",
		"hardcore", "seasonal", "tournament", "fresh start", "beta",
		"legacy", "eoc", "soul wars");
	private static final int WORLD_SWITCHER_GROUP_ID = 69;
	private static final int WORLD_SWITCHER_LIST_CHILD_ID = 10;
	private static final int WORLD_SWITCHER_SCROLL_CHILD_ID = 17;
	private static final Pattern WORLD_ID_PATTERN = Pattern.compile("([3-6]\\d\\d)");
	private static final Skill[] SKILL_VALUES = Skill.values();

	@Inject
	private Client client;

	@Inject
	private TargetLensConfig config;

	@Inject
	private OverlayManager overlayManager;

	@Inject
	private WorldService worldService;

	private TargetLensOverlay overlay;
	private ScheduledExecutorService writer;
	private ScheduledExecutorService worldMetadataExecutor;
	private volatile Snapshot snapshot;
	private final Object fileLock = new Object();
	private byte[] pendingJson;
	private boolean dirty;
	private long lastSampleNs;
	private long lastJsonNs;
	private ReachabilityMap cachedReach;
	private final Map<Integer, String> itemNameCache = new HashMap<>();
	private int cachedReachSceneX = Integer.MIN_VALUE;
	private int cachedReachSceneY = Integer.MIN_VALUE;
	private int cachedReachPlane = Integer.MIN_VALUE;
	private long lastReachNs;
	private List<LensObject> cachedObjects = new ArrayList<>();
	private long lastObjectsNs;
	private List<Target> cachedQuestNpcs = new ArrayList<>();
	private long lastQuestNpcsNs;
	private List<LensObject> cachedQuestObjects = new ArrayList<>();
	private long lastQuestObjectsNs;
	private List<LensItem> cachedItems = new ArrayList<>();
	private long lastItemsNs;
	private final List<SkillEntry> cachedSkills = new ArrayList<>();
	private long cachedSkillsAtMs;
	private long lastSkillsNs;
	private String cachedSkillsPlayer;
	private volatile List<Integer> cachedSafeWorlds = Collections.emptyList();
	private volatile Set<Integer> cachedSafeWorldSet = Collections.emptySet();
	private List<LensWidget> cachedWidgets = new ArrayList<>();
	private long lastWidgetsNs;
	private Map<String, int[]> cachedTabs = new LinkedHashMap<>();
	private int[] cachedInventoryBounds;
	private long lastErrorLogNs;
	private String lastError = "";

	static final class Target
	{
		int index;
		int id;
		String name = "?";
		String category = "enemy";
		int combatLevel;
		int worldX;
		int worldY;
		int plane;
		int distance;
		int healthRatio = -1;
		int healthScale = -1;
		boolean dead;
		boolean targetingMe;
		boolean attackable;
		boolean reachable = true;
		List<String> actions = new ArrayList<>();
		int animation;
		boolean hasHull;
		int hullX;
		int hullY;
		int hullW;
		int hullH;
		boolean hasTile;
		int tileX;
		int tileY;
		boolean hasHit;
		int hitX;
		int hitY;
		boolean hasScreen;
		int screenX;
		int screenY;
		boolean hasMinimap;
		int minimapX;
		int minimapY;
	}

	static final class PlayerInfo
	{
		String name = "?";
		int worldX;
		int worldY;
		int plane;
		int healthRatio = -1;
		int healthScale = -1;
		boolean dead;
		int animation = -1;
		int targeting = -1;
		boolean hasHull;
		int hullX;
		int hullY;
		int hullW;
		int hullH;
		boolean hasTile;
		int tileX;
		int tileY;
		boolean hasHit;
		int hitX;
		int hitY;
		boolean hasScreen;
		int screenX;
		int screenY;
	}

	static final class LensObject
	{
		int id;
		String name = "?";
		String category = "object";
		String kind = "game";
		List<String> actions = new ArrayList<>();
		int worldX;
		int worldY;
		int plane;
		int distance;
		boolean reachable = true;
		boolean hasHull;
		int hullX;
		int hullY;
		int hullW;
		int hullH;
		boolean hasTile;
		int tileX;
		int tileY;
		boolean hasHit;
		int hitX;
		int hitY;
		boolean hasScreen;
		int screenX;
		int screenY;
	}

	static final class LensItem
	{
		int id;
		String name = "?";
		int quantity;
		int ownership;
		int worldX;
		int worldY;
		int plane;
		int distance;
		boolean reachable = true;
		boolean hasTile;
		int tileX;
		int tileY;
		boolean hasHit;
		int hitX;
		int hitY;
		boolean hasScreen;
		int screenX;
		int screenY;
	}

	static final class LensMenuEntry
	{
		String option = "?";
		String target = "";
		int identifier;
	}

	static final class LensMenu
	{
		int x;
		int y;
		int width;
		int height;
		List<LensMenuEntry> entries = new ArrayList<>();
	}

	static final class LensWidget
	{
		int id;
		int group;
		int child;
		int index;
		String text = "";
		boolean hasBounds;
		int x;
		int y;
		int width;
		int height;
	}

	static final class InventoryEntry
	{
		int slot;
		int id;
		String name = "";
		int quantity;
	}

	static final class SkillEntry
	{
		String key = "";
		int xp;
		int level;
		int boosted;
	}

	static final class WorldRow
	{
		int world;
		int x;
		int y;
		int width;
		int height;
		boolean safe;
	}

	static final class Snapshot
	{
		long ts;
		String gameState = "UNKNOWN";
		int world;
		List<Integer> worldCandidates = new ArrayList<>();
		boolean hasWorldUi;
		boolean hasWorldSwitcher;
		int worldSwitcherX;
		int worldSwitcherY;
		int worldSwitcherWidth;
		int worldSwitcherHeight;
		boolean hasWorldViewport;
		int worldViewportX;
		int worldViewportY;
		int worldViewportWidth;
		int worldViewportHeight;
		List<WorldRow> worldRows = new ArrayList<>();
		int canvasW;
		int canvasH;
		boolean resized;
		boolean hasCanvasScreen;
		int canvasScreenX;
		int canvasScreenY;
		int viewportX;
		int viewportY;
		int cameraYaw;
		int cameraPitch;
		int tick;
		boolean hasReach;
		int reachX;
		int reachY;
		int reachW;
		int reachH;
		String reachBits;
		boolean hasInventory;
		int inventoryUsed;
		int inventorySlots;
		List<InventoryEntry> inventoryItems = new ArrayList<>();
		boolean hasSkills;
		long skillsAtMs;
		List<SkillEntry> skills = new ArrayList<>();
		PlayerInfo player;
		List<Target> targets = new ArrayList<>();
		List<Target> questTargets = new ArrayList<>();
		List<LensObject> objects = new ArrayList<>();
		List<LensObject> questObjects = new ArrayList<>();
		List<LensItem> items = new ArrayList<>();
		LensMenu menu;
		List<LensWidget> widgets = new ArrayList<>();
		Map<String, int[]> tabs = new LinkedHashMap<>();
		int[] inventoryBounds;
	}

	@Provides
	TargetLensConfig provideConfig(ConfigManager configManager)
	{
		return configManager.getConfig(TargetLensConfig.class);
	}

	@Override
	protected void startUp() throws Exception
	{
		log.info("Target Lens starting");
		overlay = new TargetLensOverlay(this, config);
		overlayManager.add(overlay);
		lastSampleNs = 0L;
		lastJsonNs = 0L;
		cachedReach = null;
		cachedObjects = new ArrayList<>();
		lastObjectsNs = 0L;
		cachedQuestNpcs = new ArrayList<>();
		lastQuestNpcsNs = 0L;
		cachedQuestObjects = new ArrayList<>();
		lastQuestObjectsNs = 0L;
		cachedItems = new ArrayList<>();
		lastItemsNs = 0L;
		cachedSkills.clear();
		cachedSkillsAtMs = 0L;
		cachedSkillsPlayer = null;
		lastSkillsNs = 0L;
		cachedSafeWorlds = Collections.emptyList();
		cachedSafeWorldSet = Collections.emptySet();
		cachedWidgets = new ArrayList<>();
		lastWidgetsNs = 0L;
		cachedTabs = new LinkedHashMap<>();
		cachedInventoryBounds = null;
		writer = Executors.newSingleThreadScheduledExecutor(r ->
		{
			Thread thread = new Thread(r, "target-lens-writer");
			thread.setDaemon(true);
			return thread;
		});
		writer.scheduleWithFixedDelay(this::flushFile, 40L, 40L, TimeUnit.MILLISECONDS);
		worldMetadataExecutor = Executors.newSingleThreadScheduledExecutor(r ->
		{
			Thread thread = new Thread(r, "target-lens-world-metadata");
			thread.setDaemon(true);
			return thread;
		});
		worldMetadataExecutor.scheduleWithFixedDelay(
			this::refreshSafeWorlds,
			0L,
			WORLD_METADATA_REFRESH_MS,
			TimeUnit.MILLISECONDS);
	}

	@Override
	protected void shutDown() throws Exception
	{
		if (overlay != null)
		{
			overlayManager.remove(overlay);
			overlay = null;
		}
		if (writer != null)
		{
			writer.shutdownNow();
			writer = null;
		}
		if (worldMetadataExecutor != null)
		{
			worldMetadataExecutor.shutdownNow();
			worldMetadataExecutor = null;
		}
		cachedSafeWorlds = Collections.emptyList();
		cachedSafeWorldSet = Collections.emptySet();
		snapshot = null;
		log.info("Target Lens stopped");
	}

	Snapshot getSnapshot()
	{
		return snapshot;
	}

	@Subscribe
	public void onClientTick(ClientTick event)
	{
		// ClientTick fires every client tick (20 ms); keeping sampling here
		// rather than in BeforeRender avoids running heavy scene capture in
		// the render callback and keeps the JSON fresh even when the window
		// is covered or on the login screen.
		sample();
	}

	private void sample()
	{
		if (client == null || config == null)
		{
			return;
		}
		try
		{
			long now = System.nanoTime();
			if (now - lastSampleNs < SAMPLE_INTERVAL_NS)
			{
				return;
			}
			lastSampleNs = now;
			Snapshot snap = capture();
			snapshot = snap;
			int intervalMs = config.writeIntervalMs();
			if (intervalMs < 20)
			{
				intervalMs = 20;
			}
			else if (intervalMs > 1000)
			{
				intervalMs = 1000;
			}
			if (lastJsonNs == 0L || now - lastJsonNs >= intervalMs * 1_000_000L)
			{
				lastJsonNs = now;
				byte[] bytes = buildJson(snap).getBytes(StandardCharsets.UTF_8);
				synchronized (fileLock)
				{
					pendingJson = bytes;
					dirty = true;
				}
			}
		}
		catch (Throwable t)
		{
			logError(t);
		}
	}

	private Snapshot capture()
	{
		Snapshot snap = new Snapshot();
		snap.ts = System.currentTimeMillis();
		GameState state = client.getGameState();
		snap.gameState = state == null ? "UNKNOWN" : state.name();
		snap.canvasW = client.getCanvasWidth();
		snap.canvasH = client.getCanvasHeight();
		snap.resized = client.isResized();
		snap.viewportX = client.getViewportXOffset();
		snap.viewportY = client.getViewportYOffset();
		snap.cameraYaw = client.getCameraYaw();
		captureWorldInfo(snap);
		snap.cameraPitch = client.getCameraPitch();
		snap.tick = client.getTickCount();
		Canvas canvas = client.getCanvas();
		if (canvas != null)
		{
			try
			{
				java.awt.Point loc = canvas.getLocationOnScreen();
				snap.canvasScreenX = loc.x;
				snap.canvasScreenY = loc.y;
				snap.hasCanvasScreen = true;
			}
			catch (Throwable ignored)
			{
				// window minimised or not showing yet
			}
		}
		if (state != GameState.LOGGED_IN)
		{
			return snap;
		}
		Player local = client.getLocalPlayer();
		if (local == null)
		{
			return snap;
		}
		try
		{
			ItemContainer inventory = client.getItemContainer(InventoryID.INVENTORY);
			Item[] inventoryItems = inventory == null ? null : inventory.getItems();
			if (inventoryItems != null)
			{
				int used = 0;
				snap.inventoryItems.clear();
				for (int slot = 0; slot < inventoryItems.length; slot++)
				{
					Item item = inventoryItems[slot];
					if (item != null && item.getId() >= 0 && item.getQuantity() > 0)
					{
						used++;
						InventoryEntry entry = new InventoryEntry();
						entry.slot = slot;
						entry.id = item.getId();
						entry.quantity = item.getQuantity();
						entry.name = inventoryItemName(item.getId());
						snap.inventoryItems.add(entry);
					}
				}
				snap.hasInventory = true;
				snap.inventoryUsed = used;
				// ItemContainer.getItems() is not guaranteed to be the full
				// container width (it may be trimmed to the last item slot);
				// size() is the real slot capacity (28 for the backpack).
				snap.inventorySlots = inventory.size() > 0
					? inventory.size() : 28;
			}
		}
		catch (Throwable ignored)
		{
			// inventory container unavailable
		}
		WorldPoint playerWp = local.getWorldLocation();
		snap.player = capturePlayer(local, snap);
		captureSkills(snap, local);
		if (playerWp == null)
		{
			return snap;
		}
		Set<String> names = parseNames(config.names());
		int maxDistance = config.maxDistance();
		WorldView worldView = client.getTopLevelWorldView();
		if (worldView == null)
		{
			return snap;
		}
		long nowNs = System.nanoTime();
		ReachabilityMap reach = cachedReachability(worldView, local, playerWp, nowNs);
		if (reach != null && reach.hasGrid())
		{
			snap.hasReach = true;
			snap.reachX = reach.gridBaseX();
			snap.reachY = reach.gridBaseY();
			snap.reachW = reach.gridWidth();
			snap.reachH = reach.gridHeight();
			snap.reachBits = reach.gridEncoded();
		}
		// Any other player currently interacting with a monster (or a monster
		// retaliating against another player) marks it as someone else's
		// monster: those are never exported/highlighted, so the bot cannot
		// attack them.
		List<Actor> otherPlayerTargets = new ArrayList<>();
		IndexedObjectSet<? extends Player> players = worldView.players();
		if (players != null)
		{
			for (Player player : players)
			{
				if (player == null || player == local)
				{
					continue;
				}
				Actor target = player.getInteracting();
				if (target instanceof NPC)
				{
					otherPlayerTargets.add(target);
				}
			}
		}
		IndexedObjectSet<? extends NPC> npcs = worldView.npcs();
		if (npcs != null)
		{
			List<Target> targets = new ArrayList<>();
			for (NPC npc : npcs)
			{
				if (npc == null)
				{
					continue;
				}
				try
				{
					Target target = captureNpc(npc, local, playerWp, snap, names, maxDistance, otherPlayerTargets, reach, false);
					if (target != null)
					{
						targets.add(target);
					}
				}
				catch (Throwable t)
				{
					logError(t);
				}
			}
			snap.targets = nearestTargets(targets);
		}
		if (lastQuestNpcsNs == 0L || nowNs - lastQuestNpcsNs >= OBJECT_REFRESH_NS)
		{
			try
			{
				cachedQuestNpcs = captureQuestNpcs(snap, local, playerWp, reach);
			}
			catch (Throwable t)
			{
				logError(t);
			}
			lastQuestNpcsNs = nowNs;
		}
		snap.questTargets = cachedQuestNpcs;
		boolean scanRegular = true;
		if (scanRegular)
		{
			if (lastObjectsNs == 0L || nowNs - lastObjectsNs >= OBJECT_REFRESH_NS)
			{
				try
				{
					cachedObjects = captureObjects(
						snap, playerWp, maxDistance, parseNames(config.objectNames()), reach);
				}
				catch (Throwable t)
				{
					logError(t);
				}
				lastObjectsNs = nowNs;
			}
			snap.objects = cachedObjects;
		}
		else
		{
			snap.objects = new ArrayList<>();
			lastObjectsNs = 0L;
		}
		if (lastQuestObjectsNs == 0L || nowNs - lastQuestObjectsNs >= OBJECT_REFRESH_NS)
		{
			try
			{
				cachedQuestObjects = captureQuestObjects(snap, playerWp, reach);
			}
			catch (Throwable t)
			{
				logError(t);
			}
			lastQuestObjectsNs = nowNs;
		}
		snap.questObjects = cachedQuestObjects;
		if (config.showGroundItems())
		{
			if (lastItemsNs == 0L || nowNs - lastItemsNs >= ITEM_REFRESH_NS)
			{
				try
				{
					cachedItems = captureItems(snap, playerWp, maxDistance, reach);
				}
				catch (Throwable t)
				{
					logError(t);
				}
				lastItemsNs = nowNs;
			}
			snap.items = cachedItems;
		}
		else
		{
			snap.items = new ArrayList<>();
			lastItemsNs = 0L;
		}
		try
		{
			snap.menu = captureMenu();
		}
		catch (Throwable t)
		{
			snap.menu = null;
		}
		if (lastWidgetsNs == 0L || nowNs - lastWidgetsNs >= WIDGET_REFRESH_NS)
		{
			try
			{
				cachedWidgets = captureWidgets(snap);
				cachedTabs = captureTabs();
				cachedInventoryBounds = captureInventoryBounds();
			}
			catch (Throwable t)
			{
				logError(t);
			}
			lastWidgetsNs = nowNs;
		}
		snap.widgets = cachedWidgets;
		snap.tabs = cachedTabs;
		snap.inventoryBounds = cachedInventoryBounds;
		return snap;
	}

	private int[] captureInventoryBounds()
	{
		try
		{
			Widget widget = client.getWidget(WidgetInfo.INVENTORY);
			if (widget != null && !widget.isHidden() && !widget.isSelfHidden())
			{
				Rectangle bounds = widget.getBounds();
				if (bounds != null && bounds.width > 0 && bounds.height > 0)
				{
					return new int[]{
						bounds.x, bounds.y, bounds.width, bounds.height
					};
				}
			}
		}
		catch (Throwable ignored)
		{
			// inventory widget unavailable
		}
		return null;
	}

	/**
	 * Export the on-screen bounds of the side-panel tabs (combat/skills/
	 * quests/inventory/equipment/prayer/magic) read-only so the Questing bot
	 * can click flashing tutorial tab hints at any resizable/fixed layout.
	 */
	private Map<String, int[]> captureTabs()
	{
		Map<String, int[]> out = new LinkedHashMap<>();
		putTab(out, "combat",
			WidgetInfo.RESIZABLE_VIEWPORT_COMBAT_TAB,
			WidgetInfo.FIXED_VIEWPORT_COMBAT_TAB);
		putTab(out, "skills",
			WidgetInfo.RESIZABLE_VIEWPORT_STATS_TAB,
			WidgetInfo.FIXED_VIEWPORT_STATS_TAB);
		putTab(out, "quests",
			WidgetInfo.RESIZABLE_VIEWPORT_QUESTS_TAB,
			WidgetInfo.FIXED_VIEWPORT_QUESTS_TAB);
		putTab(out, "inventory",
			WidgetInfo.RESIZABLE_VIEWPORT_BOTTOM_LINE_INVENTORY_TAB,
			WidgetInfo.RESIZABLE_VIEWPORT_INVENTORY_TAB,
			WidgetInfo.FIXED_VIEWPORT_INVENTORY_TAB);
		putTab(out, "equipment",
			WidgetInfo.RESIZABLE_VIEWPORT_EQUIPMENT_TAB,
			WidgetInfo.FIXED_VIEWPORT_EQUIPMENT_TAB);
		putTab(out, "prayer",
			WidgetInfo.RESIZABLE_VIEWPORT_BOTTOM_LINE_PRAYER_TAB,
			WidgetInfo.RESIZABLE_VIEWPORT_PRAYER_TAB,
			WidgetInfo.FIXED_VIEWPORT_PRAYER_TAB);
		putTab(out, "magic",
			WidgetInfo.RESIZABLE_VIEWPORT_MAGIC_TAB,
			WidgetInfo.FIXED_VIEWPORT_MAGIC_TAB);
		putTab(out, "settings",
			WidgetInfo.RESIZABLE_VIEWPORT_OPTIONS_TAB,
			WidgetInfo.FIXED_VIEWPORT_OPTIONS_TAB);
		return out;
	}

	private void putTab(Map<String, int[]> out, String key, WidgetInfo... candidates)
	{
		for (WidgetInfo info : candidates)
		{
			try
			{
				Widget widget = client.getWidget(info);
				if (widget == null || widget.isHidden() || widget.isSelfHidden())
				{
					continue;
				}
				Rectangle bounds = widget.getBounds();
				if (bounds != null && bounds.width > 0 && bounds.height > 0)
				{
					out.put(key, new int[]{
						bounds.x, bounds.y, bounds.width, bounds.height
					});
					return;
				}
			}
			catch (Throwable ignored)
			{
				// try next layout variant
			}
		}
	}

	/**
	 * Read-only widget text + bounds export (dialogue NPC/player/sprite text,
	 * option rows, continue prompt, chatbox messages and tutorial hints).
	 * Cached at 5 Hz; never modifies widgets or sends input.
	 */
	private List<LensWidget> captureWidgets(Snapshot snap)
	{
		List<LensWidget> out = new ArrayList<>();
		Widget[] roots;
		try
		{
			roots = client.getWidgetRoots();
		}
		catch (Throwable ignored)
		{
			return out;
		}
		if (roots == null)
		{
			return out;
		}
		Set<Widget> seen = Collections.newSetFromMap(new IdentityHashMap<Widget, Boolean>());
		for (Widget root : roots)
		{
			if (out.size() >= MAX_WIDGETS)
			{
				break;
			}
			collectWidget(root, seen, out, snap, 0);
		}
		return out;
	}

	private void collectWidget(
		Widget w, Set<Widget> seen, List<LensWidget> out, Snapshot snap, int depth)
	{
		if (w == null || depth > 12 || out.size() >= MAX_WIDGETS || !seen.add(w))
		{
			return;
		}
		try
		{
			if (w.isHidden() || w.isSelfHidden())
			{
				return;
			}
			String text = cleanName(w.getText());
			if (text != null && !text.isEmpty())
			{
				Rectangle b = w.getBounds();
				if (b != null && b.width > 0 && b.height > 0
					&& b.x + b.width > 0 && b.y + b.height > 0
					&& b.x < snap.canvasW && b.y < snap.canvasH)
				{
					LensWidget row = new LensWidget();
					row.id = w.getId();
					row.group = w.getId() >>> 16;
					row.child = w.getId() & 0xFFFF;
					row.index = w.getIndex();
					row.text = text.length() > 400 ? text.substring(0, 400) : text;
					row.hasBounds = true;
					row.x = b.x;
					row.y = b.y;
					row.width = b.width;
					row.height = b.height;
					out.add(row);
					if (out.size() >= MAX_WIDGETS)
					{
						return;
					}
				}
			}
		}
		catch (Throwable ignored)
		{
			// skip malformed widget entries
		}
		Widget[][] children = {w.getDynamicChildren(), w.getStaticChildren(), w.getNestedChildren()};
		for (Widget[] list : children)
		{
			if (list == null)
			{
				continue;
			}
			for (Widget child : list)
			{
				if (out.size() >= MAX_WIDGETS)
				{
					return;
				}
				collectWidget(child, seen, out, snap, depth + 1);
			}
		}
	}

	/**
	 * Export the currently open right-click/minimenu entries so the bot can
	 * click the exact "Take <item>" row instead of guessing row offsets.
	 */
	private LensMenu captureMenu()
	{
		if (!client.isMenuOpen())
		{
			return null;
		}
		Menu menu = client.getMenu();
		if (menu == null)
		{
			return null;
		}
		MenuEntry[] entries = menu.getMenuEntries();
		if (entries == null || entries.length == 0)
		{
			return null;
		}
		LensMenu out = new LensMenu();
		out.x = menu.getMenuX();
		out.y = menu.getMenuY();
		out.width = menu.getMenuWidth();
		out.height = menu.getMenuHeight();
		for (MenuEntry entry : entries)
		{
			if (entry == null)
			{
				continue;
			}
			LensMenuEntry row = new LensMenuEntry();
			row.option = cleanName(String.valueOf(entry.getOption()));
			row.target = cleanName(String.valueOf(entry.getTarget()));
			try
			{
				row.identifier = entry.getIdentifier();
			}
			catch (Throwable ignored)
			{
				row.identifier = 0;
			}
			out.entries.add(row);
		}
		return out;
	}

	private ReachabilityMap cachedReachability(
		WorldView worldView, Player local, WorldPoint playerWp, long nowNs)
	{
		LocalPoint localScene = local == null ? null : local.getLocalLocation();
		if (localScene == null)
		{
			return ReachabilityMap.unavailable(worldView);
		}
		int sceneX = localScene.getSceneX();
		int sceneY = localScene.getSceneY();
		int plane = playerWp.getPlane();
		if (cachedReach == null || sceneX != cachedReachSceneX || sceneY != cachedReachSceneY
			|| plane != cachedReachPlane || nowNs - lastReachNs >= REACH_REFRESH_NS)
		{
			try
			{
				cachedReach = ReachabilityMap.build(worldView, sceneX, sceneY, plane);
			}
			catch (Throwable t)
			{
				logError(t);
				cachedReach = ReachabilityMap.unavailable(worldView);
			}
			cachedReachSceneX = sceneX;
			cachedReachSceneY = sceneY;
			cachedReachPlane = plane;
			lastReachNs = nowNs;
		}
		return cachedReach;
	}

	private PlayerInfo capturePlayer(Player local, Snapshot snap)
	{
		PlayerInfo info = new PlayerInfo();
		String name = local.getName();
		info.name = name == null ? "?" : cleanName(name);
		WorldPoint wp = local.getWorldLocation();
		if (wp != null)
		{
			info.worldX = wp.getX();
			info.worldY = wp.getY();
			info.plane = wp.getPlane();
		}
		info.healthRatio = local.getHealthRatio();
		info.healthScale = local.getHealthScale();
		try
		{
			info.dead = local.isDead();
			info.animation = local.getAnimation();
			Actor interacting = local.getInteracting();
			if (interacting instanceof NPC)
			{
				info.targeting = ((NPC) interacting).getIndex();
			}
		}
		catch (Throwable ignored)
		{
			// leave animation/target defaults
		}
		Rectangle bounds = hullBounds(local);
		int[] tile = tileCentre(local);
		int[] hit = clickPoint(bounds, tile);
		if (bounds != null)
		{
			info.hasHull = true;
			info.hullX = bounds.x;
			info.hullY = bounds.y;
			info.hullW = bounds.width;
			info.hullH = bounds.height;
		}
		if (tile != null)
		{
			info.hasTile = true;
			info.tileX = tile[0];
			info.tileY = tile[1];
		}
		if (hit != null)
		{
			info.hasHit = true;
			info.hitX = hit[0];
			info.hitY = hit[1];
			if (snap.hasCanvasScreen)
			{
				info.hasScreen = true;
				info.screenX = hit[0] + snap.canvasScreenX;
				info.screenY = hit[1] + snap.canvasScreenY;
			}
		}
		return info;
	}

	private static List<Target> nearestTargets(List<Target> targets)
	{
		targets.sort(Comparator.comparingInt((Target t) -> t.distance).thenComparingInt(t -> t.index));
		return targets.size() > MAX_TARGETS ? new ArrayList<>(targets.subList(0, MAX_TARGETS)) : targets;
	}

	private Target captureNpc(
		NPC npc,
		Player local,
		WorldPoint playerWp,
		Snapshot snap,
		Set<String> names,
		int maxDistance,
		List<Actor> otherPlayerTargets,
		ReachabilityMap reach,
		boolean questMode
	)
	{
		NPCComposition baseComp = npc.getComposition();
		NPCComposition comp = npc.getTransformedComposition();
		if (comp == null)
		{
			comp = baseComp;
		}
		List<String> actions = new ArrayList<>();
		if (comp != null)
		{
			actions.addAll(collectOps(comp.getOps()));
		}
		// Some transformed NPC compositions expose an empty name/action table
		// even though the base composition (used by the client's right-click
		// menu) has the real Talk-to/Milk/... options (e.g. Dairy cow).  Fall
		// back to the other composition before categorising the NPC.
		if (actions.isEmpty() && baseComp != null && baseComp != comp)
		{
			actions.addAll(collectOps(baseComp.getOps()));
		}
		boolean attackable = false;
		for (String op : actions)
		{
			if (op.toLowerCase(Locale.ROOT).startsWith("attack"))
			{
				attackable = true;
				break;
			}
		}
		String name = npc.getName();
		if (name == null || cleanName(name).isEmpty())
		{
			if (comp != null)
			{
				name = comp.getName();
			}
		}
		if ((name == null || cleanName(name).isEmpty())
			&& baseComp != null && baseComp != comp)
		{
			name = baseComp.getName();
		}
		name = name == null ? "?" : cleanName(name);
		if (name.isEmpty())
		{
			name = "?";
		}
		String category = npcCategory(name, actions, attackable);
		if (questMode)
		{
			// Questing feed: generic talkable NPCs (quest givers, instructors,
			// shopkeepers, ...) regardless of the overlay checkboxes or the
			// optional NPC name filter. Enemy/fishing/bank NPCs already have
			// their own arrays; only export the generic "npc" category here.
			if (!"npc".equals(category) || actions.isEmpty())
			{
				return null;
			}
		}
		else if ("fishing".equals(category))
		{
			// Fishing spots are always exported for the fishing bot even when
			// their overlay checkbox is off or a combat name filter is set.
		}
		else if (!showNpcCategory(category) || (!names.isEmpty() && !names.contains(name.toLowerCase(Locale.ROOT))))
		{
			return null;
		}
		if ("enemy".equals(category)
			&& isEngagedByOther(npc, local, otherPlayerTargets))
		{
			return null; // someone else's monster: never highlight or attack it
		}
		WorldPoint wp = npc.getWorldLocation();
		if (wp == null || wp.getPlane() != playerWp.getPlane())
		{
			return null;
		}
		// Keep the NPC the player is actively interacting with in the feed even
		// if it is momentarily off-canvas or outside the normal export radius:
		// the bot uses it to verify the kill and to avoid switching targets
		// while still in combat.
		boolean playerTarget = false;
		try
		{
			playerTarget = local != null && local.getInteracting() == npc;
		}
		catch (Throwable ignored)
		{
			// keep false
		}
		int distance = wp.distanceTo(playerWp);
		if (distance > maxDistance && !playerTarget)
		{
			return null;
		}
		Rectangle bounds = hullBounds(npc);
		int[] tile = tileCentre(npc);
		int[] hit = clickPoint(bounds, tile);
		if (hit == null && !playerTarget)
		{
			return null;
		}
		int cw = snap.canvasW;
		int ch = snap.canvasH;
		boolean offCanvas = bounds != null
			&& (bounds.x + bounds.width < 0 || bounds.y + bounds.height < 0
				|| bounds.x > cw || bounds.y > ch);
		if (hit != null && (hit[0] < 2 || hit[1] < 2
			|| hit[0] >= cw - 2 || hit[1] >= ch - 2))
		{
			offCanvas = true;
		}
		if (offCanvas && !playerTarget)
		{
			return null;
		}
		Target target = new Target();
		target.index = npc.getIndex();
		target.id = npc.getId();
		target.name = name;
		target.category = category;
		target.combatLevel = npc.getCombatLevel();
		target.worldX = wp.getX();
		target.worldY = wp.getY();
		target.plane = wp.getPlane();
		target.distance = distance;
		target.healthRatio = npc.getHealthRatio();
		target.healthScale = npc.getHealthScale();
		target.dead = npc.isDead();
		target.targetingMe = npc.getInteracting() == local;
		target.attackable = attackable;
		target.actions = actions;
		target.animation = npc.getAnimation();
		int npcSize = comp == null ? 1 : Math.max(1, comp.getSize());
		if ("fishing".equals(category))
		{
			// Fishing spots sit on water/unwalkable tiles; they are fishable
			// when a reachable shore/dock tile exists next to the spot.
			target.reachable = reach.nearbyReachable(
				target.worldX, target.worldY, Math.max(2, npcSize));
		}
		else
		{
			target.reachable = reach.footprintReachable(
				target.worldX, target.worldY, npcSize, npcSize);
		}
		if (bounds != null)
		{
			target.hasHull = true;
			target.hullX = bounds.x;
			target.hullY = bounds.y;
			target.hullW = bounds.width;
			target.hullH = bounds.height;
		}
		if (tile != null)
		{
			target.hasTile = true;
			target.tileX = tile[0];
			target.tileY = tile[1];
		}
		if (hit != null)
		{
			target.hasHit = true;
			target.hitX = hit[0];
			target.hitY = hit[1];
			if (snap.hasCanvasScreen && !offCanvas)
			{
				target.hasScreen = true;
				target.screenX = hit[0] + snap.canvasScreenX;
				target.screenY = hit[1] + snap.canvasScreenY;
			}
		}
		try
		{
			net.runelite.api.Point mini = npc.getMinimapLocation();
			if (mini != null)
			{
				target.hasMinimap = true;
				target.minimapX = mini.getX();
				target.minimapY = mini.getY();
			}
		}
		catch (Throwable ignored)
		{
			// no minimap location available
		}
		return target;
	}

	/**
	 * Export generic talkable NPCs for the Questing bot (no name filter and no
	 * overlay checkbox dependency).  Cached on the object refresh cadence.
	 */
	private List<Target> captureQuestNpcs(
		Snapshot snap, Player local, WorldPoint playerWp, ReachabilityMap reach)
	{
		List<Target> out = new ArrayList<>();
		WorldView worldView = client.getTopLevelWorldView();
		if (worldView == null)
		{
			return out;
		}
		IndexedObjectSet<? extends NPC> npcs = worldView.npcs();
		if (npcs == null)
		{
			return out;
		}
		List<Actor> noOtherTargets = new ArrayList<>();
		Set<String> noNames = new HashSet<>();
		for (NPC npc : npcs)
		{
			if (npc == null)
			{
				continue;
			}
			try
			{
				Target target = captureNpc(
					npc, local, playerWp, snap, noNames, QUEST_RADIUS,
					noOtherTargets, reach, true);
				if (target != null)
				{
					out.add(target);
				}
			}
			catch (Throwable t)
			{
				logError(t);
			}
		}
		out.sort(Comparator.comparingInt((Target t) -> t.distance).thenComparingInt(t -> t.index));
		if (out.size() > MAX_QUEST_NPCS)
		{
			out = new ArrayList<>(out.subList(0, MAX_QUEST_NPCS));
		}
		return out;
	}

	private List<LensObject> captureObjects(
		Snapshot snap,
		WorldPoint playerWp,
		int maxDistance,
		Set<String> nameFilter,
		ReachabilityMap reach
	)
	{
		List<LensObject> out = new ArrayList<>();
		WorldView worldView = client.getTopLevelWorldView();
		if (worldView == null)
		{
			return out;
		}
		Scene scene = worldView.getScene();
		if (scene == null)
		{
			return out;
		}
		Tile[][][] tiles = scene.getTiles();
		if (tiles == null)
		{
			return out;
		}
		int plane = playerWp.getPlane();
		if (plane < 0 || plane >= tiles.length || tiles[plane] == null)
		{
			return out;
		}
		Player local = client.getLocalPlayer();
		LocalPoint localPoint = local == null ? null : local.getLocalLocation();
		if (localPoint == null)
		{
			return out;
		}
		Tile[][] planeTiles = tiles[plane];
		int radius = Math.min(MAX_SCAN_RADIUS, Math.max(1, maxDistance) + 1);
		radius = Math.max(radius, NAV_OBJECT_RADIUS);
		int tileMaxDistance = Math.max(maxDistance, NAV_OBJECT_RADIUS);
		int px = localPoint.getSceneX();
		int py = localPoint.getSceneY();
		int minX = Math.max(0, px - radius);
		int maxX = Math.min(planeTiles.length - 1, px + radius);
		Set<String> seen = new HashSet<>();
		for (int x = minX; x <= maxX; x++)
		{
			Tile[] column = planeTiles[x];
			if (column == null)
			{
				continue;
			}
			int minY = Math.max(0, py - radius);
			int maxY = Math.min(column.length - 1, py + radius);
			for (int y = minY; y <= maxY; y++)
			{
				Tile tile = column[y];
				if (tile == null)
				{
					continue;
				}
				WorldPoint tileWp = tile.getWorldLocation();
				if (tileWp == null || tileWp.distanceTo(playerWp) > tileMaxDistance)
				{
					continue;
				}
				GameObject[] gameObjects = tile.getGameObjects();
				if (gameObjects != null)
				{
					for (GameObject object : gameObjects)
					{
						addObject(out, seen, object, "game", snap, playerWp, maxDistance, nameFilter, reach, false);
					}
				}
				addObject(out, seen, tile.getWallObject(), "wall", snap, playerWp, maxDistance, nameFilter, reach, false);
				addObject(out, seen, tile.getDecorativeObject(), "decor", snap, playerWp, maxDistance, nameFilter, reach, false);
				addObject(out, seen, tile.getGroundObject(), "ground", snap, playerWp, maxDistance, nameFilter, reach, false);
			}
		}
		Comparator<LensObject> order =
			Comparator.comparingInt((LensObject o) -> o.distance).thenComparingInt(o -> o.id);
		// Keep every navigation gate/door in range even when the nearby
		// village/forest already fills the regular object quota; otherwise a
		// far cow-field gate can be truncated and the walker has no gate to
		// route to.
		List<LensObject> navigation = new ArrayList<>();
		List<LensObject> regular = new ArrayList<>();
		for (LensObject object : out)
		{
			if ("gate".equals(object.category) || "door".equals(object.category))
			{
				navigation.add(object);
			}
			else
			{
				regular.add(object);
			}
		}
		navigation.sort(order);
		regular.sort(order);
		if (regular.size() > MAX_OBJECTS)
		{
			regular = new ArrayList<>(regular.subList(0, MAX_OBJECTS));
		}
		List<LensObject> combined = new ArrayList<>(navigation.size() + regular.size());
		combined.addAll(navigation);
		combined.addAll(regular);
		combined.sort(order);
		return combined;
	}

	/**
	 * Export generic interactable objects for the Questing bot.  Same scene
	 * scan footprint as captureObjects; only category "object" entries that
	 * are genuinely on-canvas, nearest first, capped at MAX_QUEST_OBJECTS.
	 */
	private List<LensObject> captureQuestObjects(
		Snapshot snap, WorldPoint playerWp, ReachabilityMap reach)
	{
		List<LensObject> out = new ArrayList<>();
		WorldView worldView = client.getTopLevelWorldView();
		if (worldView == null)
		{
			return out;
		}
		Scene scene = worldView.getScene();
		if (scene == null)
		{
			return out;
		}
		Tile[][][] tiles = scene.getTiles();
		if (tiles == null)
		{
			return out;
		}
		int plane = playerWp.getPlane();
		if (plane < 0 || plane >= tiles.length || tiles[plane] == null)
		{
			return out;
		}
		Player local = client.getLocalPlayer();
		LocalPoint localPoint = local == null ? null : local.getLocalLocation();
		if (localPoint == null)
		{
			return out;
		}
		Tile[][] planeTiles = tiles[plane];
		int radius = QUEST_RADIUS;
		int px = localPoint.getSceneX();
		int py = localPoint.getSceneY();
		int minX = Math.max(0, px - radius);
		int maxX = Math.min(planeTiles.length - 1, px + radius);
		Set<String> seen = new HashSet<>();
		Set<String> noNames = new HashSet<>();
		for (int x = minX; x <= maxX; x++)
		{
			Tile[] column = planeTiles[x];
			if (column == null)
			{
				continue;
			}
			int minY = Math.max(0, py - radius);
			int maxY = Math.min(column.length - 1, py + radius);
			for (int y = minY; y <= maxY; y++)
			{
				Tile tile = column[y];
				if (tile == null)
				{
					continue;
				}
				WorldPoint tileWp = tile.getWorldLocation();
				if (tileWp == null || tileWp.distanceTo(playerWp) > QUEST_RADIUS)
				{
					continue;
				}
				GameObject[] gameObjects = tile.getGameObjects();
				if (gameObjects != null)
				{
					for (GameObject object : gameObjects)
					{
						addObject(out, seen, object, "game", snap, playerWp,
							QUEST_RADIUS, noNames, reach, true);
					}
				}
				addObject(out, seen, tile.getWallObject(), "wall", snap, playerWp,
					QUEST_RADIUS, noNames, reach, true);
				addObject(out, seen, tile.getDecorativeObject(), "decor", snap, playerWp,
					QUEST_RADIUS, noNames, reach, true);
				addObject(out, seen, tile.getGroundObject(), "ground", snap, playerWp,
					QUEST_RADIUS, noNames, reach, true);
			}
		}
		out.sort(Comparator.comparingInt((LensObject o) -> o.distance)
			.thenComparingInt(o -> o.id));
		if (out.size() > MAX_QUEST_OBJECTS)
		{
			out = new ArrayList<>(out.subList(0, MAX_QUEST_OBJECTS));
		}
		return out;
	}

	private void addObject(
		List<LensObject> out,
		Set<String> seen,
		TileObject object,
		String kind,
		Snapshot snap,
		WorldPoint playerWp,
		int maxDistance,
		Set<String> nameFilter,
		ReachabilityMap reach,
		boolean questMode
	)
	{
		if (object == null || object.getId() <= 0)
		{
			return;
		}
		try
		{
			int id = object.getId();
			ObjectComposition comp = client.getObjectDefinition(id);
			if (comp == null)
			{
				return;
			}
			String rawName = comp.getName();
			String name = rawName == null ? "" : cleanName(rawName);
			List<String> actions = collectOps(comp.getOps());
			// Draynor Manor basement puzzle objects are varbit scenery whose
			// composition exposes a null name and no ops (the client builds
			// "Lever A/B/..." and "Door" menu labels dynamically).  Map their
			// stable object ids so Target Lens can export clickable entries.
			if (name.isEmpty() || "null".equalsIgnoreCase(name))
			{
				if ("decor".equals(kind) && id >= 146 && id <= 151)
				{
					name = "Lever " + "ABCDEF".charAt(id - 146);
					if (actions.isEmpty())
					{
						actions.add("Pull");
					}
				}
				else if ("game".equals(kind) && id >= 137 && id <= 145)
				{
					name = "Door";
					if (actions.isEmpty())
					{
						actions.add("Open");
					}
				}
				else
				{
					return;
				}
			}
			String loweredName = name.toLowerCase(Locale.ROOT);
			boolean pollBooth = loweredName.contains("poll booth");
			boolean leverScenery = loweredName.contains("lever");
			boolean doorScenery = loweredName.contains("door");
			// Some varbit-transformed scenery (the bank poll booth, Ernest's
			// basement levers/doors) reports empty composition ops even though
			// the right-click menu offers Use/Pull/Open.  Export them and supply
			// the known default action so the questing bot can target them.
			if (pollBooth && actions.isEmpty())
			{
				actions.add("Use");
			}
			if (leverScenery && actions.isEmpty())
			{
				actions.add("Pull");
			}
			if (doorScenery && actions.isEmpty())
			{
				actions.add("Open");
			}
			boolean useOnScenery = "fire".equals(loweredName)
				|| loweredName.contains("cooking range")
				|| loweredName.contains("cooking stove")
				|| pollBooth
				|| leverScenery;
			if (actions.isEmpty() && !(questMode && useOnScenery))
			{
				return;
			}
			String category = objectCategory(name, actions);
			if (questMode)
			{
				// Questing feed: generic interactable objects (bookcases,
				// levers, ladders, stairs, ranges, anvils, bushes, ...) within
				// range, regardless of the overlay checkboxes or the optional
				// objectNames filter.  Trees/banks/doors/gates already have
				// their own always-on export categories in objects.
				if (!"object".equals(category))
				{
					return;
				}
			}
			else
			{
				if (category == null || !showObjectCategory(category))
				{
					return;
				}
				if (!nameFilter.isEmpty() && !nameFilter.contains(name.toLowerCase(Locale.ROOT)))
				{
					return;
				}
			}
			boolean navigationObject = !questMode
				&& ("gate".equals(category) || "door".equals(category));
			WorldPoint wp = object.getWorldLocation();
			if (wp == null || wp.getPlane() != playerWp.getPlane())
			{
				return;
			}
			int distance = wp.distanceTo(playerWp);
			boolean treeObject = "tree".equals(category);
			int objectRadius = questMode ? QUEST_RADIUS
				: (navigationObject ? NAV_OBJECT_RADIUS
					: (treeObject ? TREE_OBJECT_RADIUS : maxDistance));
			if (distance > objectRadius)
			{
				return;
			}
			String key = kind + ":" + id + ":" + wp.getX() + ":" + wp.getY();
			if (!seen.add(key))
			{
				return;
			}
			Rectangle bounds = objectBounds(object);
			Polygon tilePoly = null;
			try
			{
				tilePoly = object.getCanvasTilePoly();
			}
			catch (Throwable ignored)
			{
				// tile poly unavailable
			}
			int[] tile = polygonCentre(tilePoly);
			int[] hit = clickPoint(bounds, tile);
			int cw = snap.canvasW;
			int ch = snap.canvasH;
			boolean visibleHit = hit != null
				&& !(bounds != null
					&& (bounds.x + bounds.width < 0 || bounds.y + bounds.height < 0
						|| bounds.x > cw || bounds.y > ch))
				&& hit[0] >= 2 && hit[1] >= 2 && hit[0] < cw - 2 && hit[1] < ch - 2;
			// Gates/doors are navigation metadata: export them whenever they are
			// in scan range even if the current camera angle puts them off-screen.
			// The walker can then route to the correct entrance; once the object is
			// visible its click point is included on a fresh sample.
			if (!visibleHit && !navigationObject && !pollBooth && !leverScenery)
			{
				return;
			}
			LensObject entry = new LensObject();
			entry.id = id;
			entry.name = name;
			entry.category = category;
			entry.kind = kind;
			entry.actions = actions;
			entry.worldX = wp.getX();
			entry.worldY = wp.getY();
			entry.plane = wp.getPlane();
			entry.distance = distance;
			int sizeX = Math.max(1, comp.getSizeX());
			int sizeY = Math.max(1, comp.getSizeY());
			entry.reachable = reach.objectReachable(wp.getX(), wp.getY(), sizeX, sizeY);
			if (visibleHit && bounds != null)
			{
				entry.hasHull = true;
				entry.hullX = bounds.x;
				entry.hullY = bounds.y;
				entry.hullW = bounds.width;
				entry.hullH = bounds.height;
			}
			if (tile != null)
			{
				entry.hasTile = true;
				entry.tileX = tile[0];
				entry.tileY = tile[1];
			}
			if (visibleHit)
			{
				entry.hasHit = true;
				entry.hitX = hit[0];
				entry.hitY = hit[1];
				if (snap.hasCanvasScreen)
				{
					entry.hasScreen = true;
					entry.screenX = hit[0] + snap.canvasScreenX;
					entry.screenY = hit[1] + snap.canvasScreenY;
				}
			}
			out.add(entry);
		}
		catch (Throwable ignored)
		{
			// skip malformed object entries
		}
	}

	private List<LensItem> captureItems(
		Snapshot snap, WorldPoint playerWp, int maxDistance, ReachabilityMap reach)
	{
		List<LensItem> out = new ArrayList<>();
		WorldView worldView = client.getTopLevelWorldView();
		if (worldView == null)
		{
			return out;
		}
		Scene scene = worldView.getScene();
		if (scene == null)
		{
			return out;
		}
		Tile[][][] tiles = scene.getTiles();
		if (tiles == null)
		{
			return out;
		}
		int plane = playerWp.getPlane();
		if (plane < 0 || plane >= tiles.length || tiles[plane] == null)
		{
			return out;
		}
		Player local = client.getLocalPlayer();
		LocalPoint localPoint = local == null ? null : local.getLocalLocation();
		if (localPoint == null)
		{
			return out;
		}
		Tile[][] planeTiles = tiles[plane];
		int radius = Math.min(MAX_SCAN_RADIUS, Math.max(1, maxDistance) + 1);
		int px = localPoint.getSceneX();
		int py = localPoint.getSceneY();
		int minX = Math.max(0, px - radius);
		int maxX = Math.min(planeTiles.length - 1, px + radius);
		for (int x = minX; x <= maxX; x++)
		{
			Tile[] column = planeTiles[x];
			if (column == null)
			{
				continue;
			}
			int minY = Math.max(0, py - radius);
			int maxY = Math.min(column.length - 1, py + radius);
			for (int y = minY; y <= maxY; y++)
			{
				Tile tile = column[y];
				if (tile == null)
				{
					continue;
				}
				List<TileItem> groundItems;
				try
				{
					groundItems = tile.getGroundItems();
				}
				catch (Throwable t)
				{
					continue;
				}
				if (groundItems == null || groundItems.isEmpty())
				{
					continue;
				}
				WorldPoint tileWp = tile.getWorldLocation();
				if (tileWp == null || tileWp.getPlane() != playerWp.getPlane())
				{
					continue;
				}
				int distance = tileWp.distanceTo(playerWp);
				if (distance > maxDistance)
				{
					continue;
				}
				Polygon poly = null;
				try
				{
					LocalPoint tileLocal = tile.getLocalLocation();
					if (tileLocal != null)
					{
						poly = Perspective.getCanvasTilePoly(client, tileLocal);
					}
				}
				catch (Throwable ignored)
				{
					// tile poly unavailable
				}
				int[] tileCentre = polygonCentre(poly);
				if (tileCentre == null)
				{
					continue;
				}
				int cw = snap.canvasW;
				int ch = snap.canvasH;
				if (tileCentre[0] < 2 || tileCentre[1] < 2
					|| tileCentre[0] >= cw - 2 || tileCentre[1] >= ch - 2)
				{
					continue;
				}
				for (TileItem item : groundItems)
				{
					if (item == null)
					{
						continue;
					}
					try
					{
						int id = item.getId();
						String name = "item " + id;
						try
						{
							ItemComposition def = client.getItemDefinition(id);
							if (def != null && def.getName() != null)
							{
								String cleaned = cleanName(def.getName());
								if (!cleaned.isEmpty())
								{
									name = cleaned;
								}
							}
						}
						catch (Throwable ignored)
						{
							// keep fallback name
						}
						LensItem entry = new LensItem();
						entry.id = id;
						entry.name = name;
						entry.quantity = item.getQuantity();
						try
						{
							entry.ownership = item.getOwnership();
						}
						catch (Throwable ignored)
						{
							entry.ownership = 0;
						}
						entry.worldX = tileWp.getX();
						entry.worldY = tileWp.getY();
						entry.plane = tileWp.getPlane();
						entry.distance = distance;
						entry.reachable = reach.sceneTileReachable(x, y);
						entry.hasTile = true;
						entry.tileX = tileCentre[0];
						entry.tileY = tileCentre[1];
						entry.hasHit = true;
						entry.hitX = tileCentre[0];
						entry.hitY = tileCentre[1];
						if (snap.hasCanvasScreen)
						{
							entry.hasScreen = true;
							entry.screenX = tileCentre[0] + snap.canvasScreenX;
							entry.screenY = tileCentre[1] + snap.canvasScreenY;
						}
						out.add(entry);
					}
					catch (Throwable ignored)
					{
						// skip malformed ground item
					}
				}
			}
		}
		out.sort(Comparator.comparingInt((LensItem i) -> i.distance).thenComparingInt(i -> i.id));
		if (out.size() > MAX_ITEMS)
		{
			out = new ArrayList<>(out.subList(0, MAX_ITEMS));
		}
		return out;
	}

	private static boolean isEngagedByOther(
		NPC npc, Player local, List<Actor> otherPlayerTargets)
	{
		try
		{
			Actor npcTarget = npc.getInteracting();
			if (npcTarget instanceof Player && npcTarget != local)
			{
				return true;
			}
		}
		catch (Throwable ignored)
		{
			// fall through to checking other players' targets
		}
		for (Actor target : otherPlayerTargets)
		{
			if (target == npc)
			{
				return true;
			}
			if (target instanceof NPC && ((NPC) target).getIndex() == npc.getIndex())
			{
				return true;
			}
		}
		return false;
	}

	private static String npcCategory(String name, List<String> actions, boolean attackable)
	{
		String lower = name.toLowerCase(Locale.ROOT);
		if (lower.contains("fishing"))
		{
			return "fishing";
		}
		for (String op : actions)
		{
			String normalized = op.toLowerCase(Locale.ROOT);
			if (normalized.equals("bank") || normalized.startsWith("bank "))
			{
				return "bank";
			}
			if (normalized.equals("net") || normalized.equals("small net")
				|| normalized.equals("big net")
				|| normalized.equals("lure") || normalized.equals("bait")
				|| normalized.equals("cage") || normalized.equals("harpoon"))
			{
				return "fishing";
			}
		}
		if (attackable)
		{
			return "enemy";
		}
		if (lower.contains("banker"))
		{
			return "bank";
		}
		return "npc";
	}

	private boolean showNpcCategory(String category)
	{
		switch (category)
		{
			case "enemy":
				return config.showEnemies();
			case "fishing":
				return config.showFishingSpots();
			case "bank":
				return config.showBanks();
			default:
				return false;
		}
	}

	/**
	 * Returns "tree" for choppable trees, "bank" for bank booths/chests,
	 * "gate"/"door" for openable gates/doors (only while an Open action is
	 * present), "object" for other interactable objects, or null for trees
	 * that must never be highlighted (dead trees / stumps).
	 */
	private static String objectCategory(String name, List<String> actions)
	{
		String lower = name.toLowerCase(Locale.ROOT);
		boolean chop = false;
		boolean bank = false;
		boolean open = false;
		for (String op : actions)
		{
			String normalized = op.toLowerCase(Locale.ROOT);
			if (normalized.contains("chop down"))
			{
				chop = true;
			}
			if (normalized.equals("open") || normalized.startsWith("open "))
			{
				open = true;
			}
			if (normalized.equals("bank") || normalized.startsWith("bank "))
			{
				bank = true;
			}
		}
		if (chop && (lower.contains("dead") || lower.contains("stump")))
		{
			return null;
		}
		if (chop)
		{
			return "tree";
		}
		if (open && lower.contains("gate"))
		{
			return "gate";
		}
		if (open && lower.contains("door"))
		{
			return "door";
		}
		if (bank || (lower.contains("bank") && !actions.isEmpty()))
		{
			return "bank";
		}
		return "object";
	}

	private boolean showObjectCategory(String category)
	{
		switch (category)
		{
			case "tree":
				// Choppable trees are always exported for the woodcutting bot
				// (the Show choppable trees checkbox only hides overlay boxes).
				return true;
			case "bank":
				return config.showBanks();
			case "gate":
			case "door":
				// Navigation obstacles needed by the bot to reach monsters;
				// always exported (no extra visible plugin checkbox).
				return true;
			default:
				return false;
		}
	}

	private static List<String> collectOps(EntityOps ops)
	{
		List<String> result = new ArrayList<>();
		if (ops == null)
		{
			return result;
		}
		// EntityOps.getNumOps() is not reliable for NPC compositions (it can
		// report 0/1 even when Attack/Talk-to exist), which previously made
		// goblins/spiders have no actions and fall into the "other NPCs"
		// category.  Probe indices directly; getOp throws/returns null past
		// the end.
		for (int i = 0; i < 12; i++)
		{
			String op;
			try
			{
				op = ops.getOp(i);
			}
			catch (Throwable t)
			{
				break;
			}
			if (op == null || op.isEmpty() || "null".equalsIgnoreCase(op))
			{
				continue;
			}
			result.add(op);
		}
		return result;
	}

	private static Rectangle objectBounds(TileObject object)
	{
		try
		{
			Shape shape = object.getClickbox();
			if (shape == null)
			{
				if (object instanceof GameObject)
				{
					shape = ((GameObject) object).getConvexHull();
				}
				else if (object instanceof WallObject)
				{
					shape = ((WallObject) object).getConvexHull();
				}
				else if (object instanceof DecorativeObject)
				{
					shape = ((DecorativeObject) object).getConvexHull();
				}
				else if (object instanceof GroundObject)
				{
					shape = ((GroundObject) object).getConvexHull();
				}
			}
			return shapeBounds(shape);
		}
		catch (Throwable ignored)
		{
			return null;
		}
	}

	private static Rectangle hullBounds(Actor actor)
	{
		try
		{
			return shapeBounds(actor.getConvexHull());
		}
		catch (Throwable ignored)
		{
			return null;
		}
	}

	private static Rectangle shapeBounds(Shape shape)
	{
		if (shape == null)
		{
			return null;
		}
		Rectangle bounds = shape.getBounds();
		if (bounds == null || bounds.width <= 0 || bounds.height <= 0)
		{
			return null;
		}
		if (bounds.width > 1500 || bounds.height > 1500
			|| bounds.x < -1500 || bounds.y < -1500)
		{
			return null;
		}
		return bounds;
	}

	private static int[] tileCentre(Actor actor)
	{
		try
		{
			return polygonCentre(actor.getCanvasTilePoly());
		}
		catch (Throwable ignored)
		{
			return null;
		}
	}

	private static int[] polygonCentre(Polygon poly)
	{
		if (poly == null || poly.npoints == 0)
		{
			return null;
		}
		double sx = 0.0;
		double sy = 0.0;
		for (int i = 0; i < poly.npoints; i++)
		{
			sx += poly.xpoints[i];
			sy += poly.ypoints[i];
		}
		return new int[]{
			(int) Math.round(sx / poly.npoints),
			(int) Math.round(sy / poly.npoints)
		};
	}

	private static int[] clickPoint(Rectangle bounds, int[] tile)
	{
		if (bounds != null)
		{
			return new int[]{
				bounds.x + bounds.width / 2,
				bounds.y + bounds.height / 2
			};
		}
		return tile;
	}

	private Set<String> parseNames(String raw)
	{
		Set<String> names = new HashSet<>();
		if (raw == null)
		{
			return names;
		}
		for (String part : raw.split(","))
		{
			String value = part.trim().toLowerCase(Locale.ROOT);
			if (!value.isEmpty())
			{
				names.add(value);
			}
		}
		return names;
	}

	private void refreshSafeWorlds()
	{
		try
		{
			WorldService service = worldService;
			if (service == null)
			{
				return;
			}
			WorldResult result = service.getWorlds();
			if (result == null || result.getWorlds() == null)
			{
				return;
			}
			List<net.runelite.http.api.worlds.World> safeWorlds = new ArrayList<>();
			for (net.runelite.http.api.worlds.World world : result.getWorlds())
			{
				if (world != null && isSafeWorld(world))
				{
					safeWorlds.add(world);
				}
			}
			// Prefer the least-populated safe worlds first; Python preserves
			// this preference order while matching visible switcher rows.
			safeWorlds.sort(Comparator
				.comparingInt(net.runelite.http.api.worlds.World::getPlayers)
				.thenComparingInt(net.runelite.http.api.worlds.World::getId));
			List<Integer> ids = new ArrayList<>();
			Set<Integer> idSet = new HashSet<>();
			for (net.runelite.http.api.worlds.World world : safeWorlds)
			{
				int id = world.getId();
				if (id > 0 && idSet.add(id))
				{
					ids.add(id);
				}
			}
			cachedSafeWorlds = Collections.unmodifiableList(ids);
			cachedSafeWorldSet = Collections.unmodifiableSet(idSet);
		}
		catch (Throwable ignored)
		{
			// world metadata is best-effort and must never crash the client
		}
	}

	private static boolean isSafeWorld(net.runelite.http.api.worlds.World world)
	{
		try
		{
			// Fail closed: RuneLite's official world list marks members-only,
			// PvP/wilderness, High Risk, Bounty, Total Level/Skill Total,
			// speedrunning, seasonal and other restricted worlds with flags.
			// Only a completely untagged normal free-to-play world is eligible,
			// so a non-member / low-total account can always join it and it is
			// never a dangerous wilderness variant.
			EnumSet<net.runelite.http.api.worlds.WorldType> types = world.getTypes();
			if (types == null || !types.isEmpty())
			{
				return false;
			}
			if (world.getPlayers() >= 1900)
			{
				return false;
			}
			String activity = world.getActivity();
			if (activity != null)
			{
				String lower = activity.toLowerCase(Locale.ROOT);
				for (String keyword : UNSAFE_WORLD_ACTIVITY_WORDS)
				{
					if (lower.contains(keyword))
					{
						return false;
					}
				}
			}
			return true;
		}
		catch (Throwable ignored)
		{
			return false;
		}
	}

	private void captureWorldInfo(Snapshot snap)
	{
		try
		{
			snap.world = client.getWorld();
		}
		catch (Throwable ignored)
		{
			snap.world = 0;
		}
		try
		{
			snap.worldCandidates.addAll(cachedSafeWorlds);
			captureWorldUi(snap);
		}
		catch (Throwable ignored)
		{
			// world metadata is best-effort/read-only
		}
	}

	private void captureWorldUi(Snapshot snap)
	{
		try
		{
			Widget switcher = client.getWidget(WidgetInfo.WORLD_SWITCHER_BUTTON);
			if (switcher != null && !switcher.isHidden())
			{
				Rectangle rect = switcher.getBounds();
				if (rect != null && rect.width > 0 && rect.height > 0)
				{
					snap.hasWorldUi = true;
					snap.hasWorldSwitcher = true;
					snap.worldSwitcherX = rect.x;
					snap.worldSwitcherY = rect.y;
					snap.worldSwitcherWidth = rect.width;
					snap.worldSwitcherHeight = rect.height;
				}
			}
			// Modern OSRS groups the real world rows under Worldswitcher LIST
			// (69:10; scroll container 69:17).  WidgetInfo.WORLD_SWITCHER_LIST
			// is an outdated alias pointing at the footer button row.
			Widget list = client.getWidget(
				WORLD_SWITCHER_GROUP_ID, WORLD_SWITCHER_LIST_CHILD_ID);
			if (list == null || list.isHidden())
			{
				list = client.getWidget(
					WORLD_SWITCHER_GROUP_ID, WORLD_SWITCHER_SCROLL_CHILD_ID);
			}
			Widget scrollArea = client.getWidget(
				WORLD_SWITCHER_GROUP_ID, WORLD_SWITCHER_SCROLL_CHILD_ID);
			if (scrollArea != null && !scrollArea.isHidden())
			{
				Rectangle clip = scrollArea.getBounds();
				if (clip != null && clip.width > 0 && clip.height > 0)
				{
					snap.hasWorldViewport = true;
					snap.worldViewportX = clip.x;
					snap.worldViewportY = clip.y;
					snap.worldViewportWidth = clip.width;
					snap.worldViewportHeight = clip.height;
				}
			}
			if (list != null && !list.isHidden())
			{
				Map<Integer, WorldRow> rows = new HashMap<>();
				Set<Integer> safeWorlds = cachedSafeWorldSet;
				collectWorldRows(list, rows, safeWorlds, 0);
				if (!rows.isEmpty())
				{
					snap.hasWorldUi = true;
					snap.worldRows.addAll(rows.values());
				}
			}
		}
		catch (Throwable ignored)
		{
			// widget tree unavailable
		}
	}

	private void collectWorldRows(
		Widget widget,
		Map<Integer, WorldRow> rows,
		Set<Integer> safeWorlds,
		int depth)
	{
		if (widget == null || depth > 8 || widget.isHidden())
		{
			return;
		}
		try
		{
			String text = widget.getText();
			if (text != null && !text.isEmpty())
			{
				String cleaned = cleanName(text);
				Matcher matcher = WORLD_ID_PATTERN.matcher(cleaned);
				if (matcher.find())
				{
					int id = Integer.parseInt(matcher.group(1));
					Rectangle rect = widget.getBounds();
					if (rect != null && rect.width > 0 && rect.height > 0)
					{
						WorldRow row = new WorldRow();
						row.world = id;
						row.x = rect.x;
						row.y = rect.y;
						row.width = rect.width;
						row.height = rect.height;
						row.safe = safeWorlds != null && safeWorlds.contains(id);
						WorldRow previous = rows.get(id);
						if (previous == null
							|| (long) row.width * row.height
								< (long) previous.width * previous.height)
						{
							rows.put(id, row);
						}
					}
				}
			}
			Widget[] staticChildren = widget.getStaticChildren();
			if (staticChildren != null)
			{
				for (Widget child : staticChildren)
				{
					collectWorldRows(child, rows, safeWorlds, depth + 1);
				}
			}
			Widget[] dynamicChildren = widget.getDynamicChildren();
			if (dynamicChildren != null)
			{
				for (Widget child : dynamicChildren)
				{
					collectWorldRows(child, rows, safeWorlds, depth + 1);
				}
			}
		}
		catch (Throwable ignored)
		{
			// malformed/transitional widget
		}
	}

	private void captureSkills(Snapshot snap, Player local)
	{
		try
		{
			long nowNs = System.nanoTime();
			String playerName = local == null || local.getName() == null
				? "" : cleanName(local.getName());
			boolean playerChanged = cachedSkillsAtMs != 0L
				&& !playerName.equals(cachedSkillsPlayer);
			if (cachedSkillsAtMs == 0L || lastSkillsNs == 0L
				|| playerChanged || nowNs - lastSkillsNs >= SKILL_REFRESH_NS)
			{
				List<SkillEntry> fresh = new ArrayList<>();
				for (Skill skill : SKILL_VALUES)
				{
					if (skill == null || skill == Skill.OVERALL)
					{
						continue;
					}
					SkillEntry entry = new SkillEntry();
					entry.key = skill.name().toLowerCase(Locale.ROOT);
					entry.xp = Math.max(0, client.getSkillExperience(skill));
					entry.level = Math.max(0, client.getRealSkillLevel(skill));
					entry.boosted = Math.max(0, client.getBoostedSkillLevel(skill));
					fresh.add(entry);
				}
				cachedSkills.clear();
				cachedSkills.addAll(fresh);
				cachedSkillsAtMs = System.currentTimeMillis();
				cachedSkillsPlayer = playerName;
				lastSkillsNs = nowNs;
			}
			if (!cachedSkills.isEmpty())
			{
				snap.hasSkills = true;
				snap.skillsAtMs = cachedSkillsAtMs;
				snap.skills.addAll(cachedSkills);
			}
		}
		catch (Throwable ignored)
		{
			// skill telemetry is best-effort/read-only
		}
	}

	private String inventoryItemName(int id)
	{
		String cached = itemNameCache.get(id);
		if (cached != null)
		{
			return cached;
		}
		String name = "item " + id;
		try
		{
			ItemComposition def = client.getItemDefinition(id);
			if (def != null && def.getName() != null)
			{
				String cleaned = cleanName(def.getName());
				if (!cleaned.isEmpty())
				{
					name = cleaned;
				}
			}
		}
		catch (Throwable ignored)
		{
			// keep fallback name
		}
		itemNameCache.put(id, name);
		return name;
	}

	private static String cleanName(String name)
	{
		return name.replaceAll("<[^>]*>", "").trim();
	}

	private String buildJson(Snapshot snap)
	{
		StringBuilder b = new StringBuilder(4096);
		b.append('{');
		b.append("\"plugin\":\"target-lens\"");
		b.append(",\"version\":1,\"ts\":").append(snap.ts);
		b.append(",\"game_state\":");
		appendString(b, snap.gameState);
		b.append(",\"world\":").append(snap.world);
		b.append(",\"world_candidates\":[");
		for (int i = 0; i < snap.worldCandidates.size(); i++)
		{
			if (i > 0)
			{
				b.append(',');
			}
			b.append(snap.worldCandidates.get(i));
		}
		b.append("],\"world_ui\":");
		if (!snap.hasWorldUi)
		{
			b.append("null");
		}
		else
		{
			b.append("{\"switcher\":");
			if (!snap.hasWorldSwitcher)
			{
				b.append("null");
			}
			else
			{
				b.append('[').append(snap.worldSwitcherX).append(',')
					.append(snap.worldSwitcherY).append(',')
					.append(snap.worldSwitcherWidth).append(',')
					.append(snap.worldSwitcherHeight).append(']');
			}
			b.append(",\"rows\":[");
			boolean firstRow = true;
			for (WorldRow row : snap.worldRows)
			{
				if (!firstRow)
				{
					b.append(',');
				}
				firstRow = false;
				b.append("{\"world\":").append(row.world)
					.append(",\"bounds\":[").append(row.x).append(',')
					.append(row.y).append(',').append(row.width).append(',')
					.append(row.height).append("],\"safe\":")
					.append(row.safe).append('}');
			}
			b.append("],\"viewport\":");
			if (!snap.hasWorldViewport)
			{
				b.append("null");
			}
			else
			{
				b.append('[').append(snap.worldViewportX).append(',')
					.append(snap.worldViewportY).append(',')
					.append(snap.worldViewportWidth).append(',')
					.append(snap.worldViewportHeight).append(']');
			}
			b.append("}");
		}
		b.append(",\"canvas\":{\"w\":").append(snap.canvasW)
			.append(",\"h\":").append(snap.canvasH)
			.append(",\"resized\":").append(snap.resized)
			.append(",\"screen_x\":").append(snap.hasCanvasScreen ? snap.canvasScreenX : -1)
			.append(",\"screen_y\":").append(snap.hasCanvasScreen ? snap.canvasScreenY : -1)
			.append(",\"viewport_x\":").append(snap.viewportX)
			.append(",\"viewport_y\":").append(snap.viewportY)
			.append(",\"camera_yaw\":").append(snap.cameraYaw)
			.append(",\"camera_pitch\":").append(snap.cameraPitch)
			.append(",\"tick\":").append(snap.tick)
			.append('}');
		b.append(",\"reach\":");
		if (!snap.hasReach || snap.reachBits == null)
		{
			b.append("null");
		}
		else
		{
			b.append("{\"x\":").append(snap.reachX)
				.append(",\"y\":").append(snap.reachY)
				.append(",\"w\":").append(snap.reachW)
				.append(",\"h\":").append(snap.reachH)
				.append(",\"bits\":");
			appendString(b, snap.reachBits);
			b.append('}');
		}
		b.append(",\"inventory\":");
		if (!snap.hasInventory)
		{
			b.append("null");
		}
		else
		{
			b.append("{\"used\":").append(snap.inventoryUsed)
				.append(",\"slots\":").append(snap.inventorySlots)
				.append(",\"items\":[");
			boolean firstInv = true;
			for (InventoryEntry entry : snap.inventoryItems)
			{
				if (!firstInv)
				{
					b.append(',');
				}
				firstInv = false;
				b.append("{\"slot\":").append(entry.slot)
					.append(",\"id\":").append(entry.id)
					.append(",\"qty\":").append(entry.quantity)
					.append(",\"name\":");
				appendString(b, entry.name);
				b.append('}');
			}
			b.append("]}");
		}
		b.append(",\"skills\":");
		if (!snap.hasSkills)
		{
			b.append("null");
		}
		else
		{
			b.append("{\"ts\":").append(snap.skillsAtMs).append(",\"entries\":{");
			boolean firstSkill = true;
			for (SkillEntry entry : snap.skills)
			{
				if (!firstSkill)
				{
					b.append(',');
				}
				firstSkill = false;
				appendString(b, entry.key);
				b.append(":{\"xp\":").append(entry.xp)
					.append(",\"level\":").append(entry.level)
					.append(",\"boosted\":").append(entry.boosted)
					.append('}');
			}
			b.append("}}");
		}
		b.append(",\"player\":");
		if (snap.player == null)
		{
			b.append("null");
		}
		else
		{
			appendPlayer(b, snap.player);
		}
		b.append(",\"npcs\":[");
		appendTargets(b, snap.targets);
		b.append("],\"objects\":[");
		appendObjects(b, snap.objects);
		b.append("],\"quest_npcs\":[");
		appendTargets(b, snap.questTargets);
		b.append("],\"quest_objects\":[");
		appendObjects(b, snap.questObjects);
		b.append("],\"items\":[");
		boolean first = true;
		for (LensItem item : snap.items)
		{
			if (!first)
			{
				b.append(',');
			}
			first = false;
			appendItem(b, item);
		}
		b.append("],\"menu\":");
		appendMenu(b, snap.menu);
		b.append(",\"widgets\":[");
		boolean firstWidget = true;
		for (LensWidget widget : snap.widgets)
		{
			if (!firstWidget)
			{
				b.append(',');
			}
			firstWidget = false;
			b.append("{\"id\":").append(widget.id)
				.append(",\"group\":").append(widget.group)
				.append(",\"child\":").append(widget.child)
				.append(",\"index\":").append(widget.index)
				.append(",\"text\":");
			appendString(b, widget.text);
			appendBoxField(b, "bounds", widget.hasBounds,
				widget.x, widget.y, widget.width, widget.height);
			b.append('}');
		}
		b.append("]");
		boolean hasInventoryBounds = snap.inventoryBounds != null
			&& snap.inventoryBounds.length == 4;
		appendBoxField(b, "inventory_bounds", hasInventoryBounds,
			hasInventoryBounds ? snap.inventoryBounds[0] : 0,
			hasInventoryBounds ? snap.inventoryBounds[1] : 0,
			hasInventoryBounds ? snap.inventoryBounds[2] : 0,
			hasInventoryBounds ? snap.inventoryBounds[3] : 0);
		b.append(",\"tabs\":{");
		boolean firstTab = true;
		for (Map.Entry<String, int[]> tab : snap.tabs.entrySet())
		{
			if (!firstTab)
			{
				b.append(',');
			}
			firstTab = false;
			appendString(b, tab.getKey());
			b.append(':');
			int[] bounds = tab.getValue();
			b.append('[').append(bounds[0]).append(',').append(bounds[1])
				.append(',').append(bounds[2]).append(',').append(bounds[3])
				.append(']');
		}
		b.append("}}");
		return b.toString();
	}

	private static void appendMenu(StringBuilder b, LensMenu menu)
	{
		if (menu == null)
		{
			b.append("null");
			return;
		}
		b.append("{\"x\":").append(menu.x)
			.append(",\"y\":").append(menu.y)
			.append(",\"width\":").append(menu.width)
			.append(",\"height\":").append(menu.height)
			.append(",\"entries\":[");
		boolean first = true;
		for (LensMenuEntry row : menu.entries)
		{
			if (!first)
			{
				b.append(',');
			}
			first = false;
			b.append("{\"option\":");
			appendString(b, row.option);
			b.append(",\"target\":");
			appendString(b, row.target);
			b.append(",\"id\":").append(row.identifier).append('}');
		}
		b.append("]}");
	}

	private static void appendPlayer(StringBuilder b, PlayerInfo p)
	{
		b.append("{\"name\":");
		appendString(b, p.name);
		b.append(",\"world\":[").append(p.worldX).append(',').append(p.worldY).append(']');
		b.append(",\"plane\":").append(p.plane);
		b.append(",\"hp\":").append(p.healthRatio);
		b.append(",\"hps\":").append(p.healthScale);
		b.append(",\"dead\":").append(p.dead);
		b.append(",\"targeting\":").append(p.targeting);
		b.append(",\"anim\":").append(p.animation);
		appendBoxField(b, "hull", p.hasHull, p.hullX, p.hullY, p.hullW, p.hullH);
		appendPointField(b, "tile", p.hasTile, p.tileX, p.tileY);
		appendPointField(b, "hit", p.hasHit, p.hitX, p.hitY);
		appendPointField(b, "screen_hit", p.hasScreen, p.screenX, p.screenY);
		b.append('}');
	}

	private static void appendTargets(StringBuilder b, List<Target> targets)
	{
		for (int i = 0; i < targets.size(); i++)
		{
			if (i > 0)
			{
				b.append(',');
			}
			appendTarget(b, targets.get(i));
		}
	}

	private static void appendTarget(StringBuilder b, Target t)
	{
		b.append("{\"index\":").append(t.index);
		b.append(",\"id\":").append(t.id);
		b.append(",\"name\":");
		appendString(b, t.name);
		b.append(",\"category\":");
		appendString(b, t.category);
		b.append(",\"level\":").append(t.combatLevel);
		b.append(",\"world\":[").append(t.worldX).append(',').append(t.worldY).append(']');
		b.append(",\"plane\":").append(t.plane);
		b.append(",\"dist\":").append(t.distance);
		b.append(",\"hp\":").append(t.healthRatio);
		b.append(",\"hps\":").append(t.healthScale);
		b.append(",\"dead\":").append(t.dead);
		b.append(",\"targeting_me\":").append(t.targetingMe);
		b.append(",\"attackable\":").append(t.attackable);
		b.append(",\"reachable\":").append(t.reachable);
		b.append(",\"anim\":").append(t.animation);
		appendActions(b, t.actions);
		appendBoxField(b, "hull", t.hasHull, t.hullX, t.hullY, t.hullW, t.hullH);
		appendPointField(b, "tile", t.hasTile, t.tileX, t.tileY);
		appendPointField(b, "hit", t.hasHit, t.hitX, t.hitY);
		appendPointField(b, "screen_hit", t.hasScreen, t.screenX, t.screenY);
		appendPointField(b, "minimap", t.hasMinimap, t.minimapX, t.minimapY);
		b.append('}');
	}

	private static void appendObjects(StringBuilder b, List<LensObject> objects)
	{
		for (int i = 0; i < objects.size(); i++)
		{
			if (i > 0)
			{
				b.append(',');
			}
			appendObject(b, objects.get(i));
		}
	}

	private static void appendObject(StringBuilder b, LensObject o)
	{
		b.append("{\"id\":").append(o.id);
		b.append(",\"kind\":");
		appendString(b, o.kind);
		b.append(",\"name\":");
		appendString(b, o.name);
		b.append(",\"category\":");
		appendString(b, o.category);
		b.append(",\"world\":[").append(o.worldX).append(',').append(o.worldY).append(']');
		b.append(",\"plane\":").append(o.plane);
		b.append(",\"dist\":").append(o.distance);
		b.append(",\"reachable\":").append(o.reachable);
		appendActions(b, o.actions);
		appendBoxField(b, "hull", o.hasHull, o.hullX, o.hullY, o.hullW, o.hullH);
		appendPointField(b, "tile", o.hasTile, o.tileX, o.tileY);
		appendPointField(b, "hit", o.hasHit, o.hitX, o.hitY);
		appendPointField(b, "screen_hit", o.hasScreen, o.screenX, o.screenY);
		b.append('}');
	}

	private static void appendItem(StringBuilder b, LensItem item)
	{
		b.append("{\"id\":").append(item.id);
		b.append(",\"name\":");
		appendString(b, item.name);
		b.append(",\"qty\":").append(item.quantity);
		b.append(",\"owner\":").append(item.ownership);
		b.append(",\"world\":[").append(item.worldX).append(',').append(item.worldY).append(']');
		b.append(",\"plane\":").append(item.plane);
		b.append(",\"dist\":").append(item.distance);
		b.append(",\"reachable\":").append(item.reachable);
		appendPointField(b, "tile", item.hasTile, item.tileX, item.tileY);
		appendPointField(b, "hit", item.hasHit, item.hitX, item.hitY);
		appendPointField(b, "screen_hit", item.hasScreen, item.screenX, item.screenY);
		b.append('}');
	}

	private static void appendActions(StringBuilder b, List<String> actions)
	{
		b.append(",\"actions\":[");
		for (int i = 0; i < actions.size(); i++)
		{
			if (i > 0)
			{
				b.append(',');
			}
			appendString(b, actions.get(i));
		}
		b.append(']');
	}

	private static void appendBoxField(
		StringBuilder b, String name, boolean present, int a, int c, int d, int e)
	{
		b.append(",\"").append(name).append("\":");
		if (present)
		{
			b.append('[').append(a).append(',').append(c).append(',')
				.append(d).append(',').append(e).append(']');
		}
		else
		{
			b.append("null");
		}
	}

	private static void appendPointField(StringBuilder b, String name, boolean present, int x, int y)
	{
		b.append(",\"").append(name).append("\":");
		if (present)
		{
			b.append('[').append(x).append(',').append(y).append(']');
		}
		else
		{
			b.append("null");
		}
	}

	private static void appendString(StringBuilder b, String value)
	{
		b.append('"');
		for (int i = 0; i < value.length(); i++)
		{
			char c = value.charAt(i);
			switch (c)
			{
				case '"':
					b.append("\\\"");
					break;
				case '\\':
					b.append("\\\\");
					break;
				case '\b':
					b.append("\\b");
					break;
				case '\f':
					b.append("\\f");
					break;
				case '\n':
					b.append("\\n");
					break;
				case '\r':
					b.append("\\r");
					break;
				case '\t':
					b.append("\\t");
					break;
				default:
					if (c < 0x20)
					{
						b.append(String.format("\\u%04x", (int) c));
					}
					else
					{
						b.append(c);
					}
			}
		}
		b.append('"');
	}

	private void flushFile()
	{
		byte[] data;
		synchronized (fileLock)
		{
			if (!dirty || pendingJson == null)
			{
				return;
			}
			data = pendingJson;
			dirty = false;
		}
		Path out = outputPath();
		try
		{
			Path parent = out.toAbsolutePath().getParent();
			if (parent != null)
			{
				Files.createDirectories(parent);
			}
			Path tmp = out.resolveSibling(out.getFileName().toString() + ".tmp");
			Files.write(tmp, data);
			try
			{
				Files.move(tmp, out, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
			}
			catch (AtomicMoveNotSupportedException ex)
			{
				Files.move(tmp, out, StandardCopyOption.REPLACE_EXISTING);
			}
		}
		catch (Throwable t)
		{
			try
			{
				Files.write(out, data);
			}
			catch (Throwable ignored)
			{
				logError(t);
			}
		}
	}

	private Path outputPath()
	{
		String raw = config.outputPath();
		if (raw == null || raw.trim().isEmpty())
		{
			raw = System.getProperty("user.home") + File.separator + ".runelite"
				+ File.separator + "target-lens.json";
		}
		return Paths.get(raw.trim());
	}

	private void logError(Throwable t)
	{
		long now = System.nanoTime();
		String message = String.valueOf(t);
		if (now - lastErrorLogNs > LOG_THROTTLE_NS || !message.equals(lastError))
		{
			lastErrorLogNs = now;
			lastError = message;
			log.warn("Target Lens: {}", message, t);
		}
	}
}

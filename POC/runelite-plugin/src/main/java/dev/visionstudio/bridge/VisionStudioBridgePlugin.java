package dev.visionstudio.bridge;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.awt.Canvas;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicReference;
import javax.inject.Inject;
import net.runelite.api.Actor;
import net.runelite.api.Client;
import net.runelite.api.GameState;
import net.runelite.api.Hitsplat;
import net.runelite.api.InventoryID;
import net.runelite.api.Item;
import net.runelite.api.ItemComposition;
import net.runelite.api.ItemContainer;
import net.runelite.api.Menu;
import net.runelite.api.MenuEntry;
import net.runelite.api.NPC;
import net.runelite.api.Perspective;
import net.runelite.api.Player;
import net.runelite.api.Scene;
import net.runelite.api.Skill;
import net.runelite.api.Tile;
import net.runelite.api.TileItem;
import net.runelite.api.WorldView;
import net.runelite.api.coords.LocalPoint;
import net.runelite.api.coords.WorldPoint;
import net.runelite.api.events.AnimationChanged;
import net.runelite.api.events.BeforeRender;
import net.runelite.api.events.ChatMessage;
import net.runelite.api.events.ClientTick;
import net.runelite.api.events.GameStateChanged;
import net.runelite.api.events.GameTick;
import net.runelite.api.events.HitsplatApplied;
import net.runelite.api.events.InteractingChanged;
import net.runelite.api.events.ItemContainerChanged;
import net.runelite.api.events.MenuOptionClicked;
import net.runelite.api.events.NpcDespawned;
import net.runelite.api.events.NpcSpawned;
import net.runelite.api.events.StatChanged;
import net.runelite.client.eventbus.Subscribe;
import net.runelite.client.plugins.Plugin;
import net.runelite.client.plugins.PluginDescriptor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Read-only local loopback snapshot bridge for Vision Studio experiments.
 *
 * <p>This plugin only reads RuneLite API state and events. It does not call menu actions,
 * mutate widgets, send input, or expose write endpoints. It binds to 127.0.0.1 only and serves
 * cached JSON snapshots produced on the RuneLite client thread.</p>
 */
@PluginDescriptor(
    name = "Vision Studio Bridge",
    description = "Read-only local loopback snapshot bridge for Vision Studio experiments.",
    tags = {"vision", "bridge", "diagnostics"},
    enabledByDefault = true,
    developerPlugin = true
)
public class VisionStudioBridgePlugin extends Plugin
{
    private static final Logger log = LoggerFactory.getLogger(VisionStudioBridgePlugin.class);
    private static final String PLUGIN_ID = "vision-studio-bridge";
    private static final String PLUGIN_VERSION = "0.1.0";
    private static final int DEFAULT_PORT = 8765;
    private static final int MAX_EVENTS = 250;
    private static final int MAX_GROUND_ITEMS = 200;
    private static final int MAX_PLAYERS = 64;
    private static final int MAX_MENU_ENTRIES = 64;
    private static final long SNAPSHOT_INTERVAL_MS = 250L;

    private final Gson gson = new GsonBuilder().serializeNulls().create();
    private final AtomicReference<String> snapshotJson = new AtomicReference<>();
    private final Deque<Map<String, Object>> events = new ArrayDeque<>();
    private final Map<Integer, String> itemNames = new ConcurrentHashMap<>();

    @Inject
    private Client client;

    private HttpServer server;
    private ExecutorService httpExecutor;
    private volatile int boundPort = DEFAULT_PORT;
    private volatile long snapshotTimestampMs;
    private volatile long snapshotSequence;
    private volatile long snapshotAttemptMs;
    private volatile long eventSequence;
    private volatile String lastError;

    @Override
    protected void startUp() throws Exception
    {
        int configuredPort = Integer.getInteger("visionstudio.bridge.port", DEFAULT_PORT);
        String envPort = System.getenv("VISIONSTUDIO_BRIDGE_PORT");
        if (envPort != null && !envPort.trim().isEmpty())
        {
            try
            {
                configuredPort = Integer.parseInt(envPort.trim());
            }
            catch (NumberFormatException ex)
            {
                log.warn("Ignoring invalid VISIONSTUDIO_BRIDGE_PORT={}", envPort);
            }
        }

        startServer(configuredPort);
        log.info("Vision Studio Bridge {} started (port {}, developer-mode read-only bridge)",
            PLUGIN_VERSION, boundPort);
    }

    @Override
    protected void shutDown() throws Exception
    {
        if (server != null)
        {
            server.stop(0);
            server = null;
        }
        if (httpExecutor != null)
        {
            httpExecutor.shutdownNow();
            httpExecutor = null;
        }
        log.info("Vision Studio Bridge stopped");
    }

    private void startServer(int configuredPort)
    {
        try
        {
            HttpServer created = HttpServer.create(new InetSocketAddress("127.0.0.1", configuredPort), 0);
            created.createContext("/health", this::handleHealth);
            created.createContext("/state", this::handleState);
            created.createContext("/events", this::handleEvents);
            httpExecutor = Executors.newFixedThreadPool(2, runnable ->
            {
                Thread thread = new Thread(runnable, "vision-studio-bridge-http");
                thread.setDaemon(true);
                return thread;
            });
            created.setExecutor(httpExecutor);
            created.start();
            server = created;
            boundPort = created.getAddress().getPort();
        }
        catch (Exception ex)
        {
            server = null;
            boundPort = configuredPort;
            lastError = "server_start: " + ex;
            log.warn("Vision Studio Bridge failed to bind 127.0.0.1:{}", configuredPort, ex);
        }
    }

    @Subscribe
    public void onClientTick(ClientTick event)
    {
        maybePublishSnapshot();
    }

    @Subscribe
    public void onBeforeRender(BeforeRender event)
    {
        maybePublishSnapshot();
    }

    @Subscribe
    public void onGameTick(GameTick event)
    {
        publishSafely();
    }

    private void maybePublishSnapshot()
    {
        long now = System.currentTimeMillis();
        if (now - snapshotAttemptMs >= SNAPSHOT_INTERVAL_MS)
        {
            snapshotAttemptMs = now;
            publishSafely();
        }
    }

    @Subscribe
    public void onGameStateChanged(GameStateChanged event)
    {
        recordEvent("game_state_changed", obj(
            "state", event.getGameState() == null ? null : event.getGameState().name()
        ));
        publishSafely();
    }

    @Subscribe
    public void onNpcSpawned(NpcSpawned event)
    {
        NPC npc = event.getNpc();
        if (npc != null)
        {
            recordEvent("npc_spawned", obj("npc", npcRef(npc)));
        }
    }

    @Subscribe
    public void onNpcDespawned(NpcDespawned event)
    {
        NPC npc = event.getNpc();
        if (npc != null)
        {
            recordEvent("npc_despawned", obj("npc", npcRef(npc)));
        }
    }

    @Subscribe
    public void onHitsplatApplied(HitsplatApplied event)
    {
        Hitsplat hitsplat = event.getHitsplat();
        recordEvent("hitsplat", obj(
            "actor", actorRef(event.getActor()),
            "hitsplat_type", hitsplat == null ? null : hitsplat.getHitsplatType(),
            "amount", hitsplat == null ? null : hitsplat.getAmount(),
            "is_mine", hitsplat == null ? null : hitsplat.isMine(),
            "is_others", hitsplat == null ? null : hitsplat.isOthers()
        ));
    }

    @Subscribe
    public void onInteractingChanged(InteractingChanged event)
    {
        recordEvent("interacting_changed", obj(
            "source", actorRef(event.getSource()),
            "target", actorRef(event.getTarget())
        ));
    }

    @Subscribe
    public void onAnimationChanged(AnimationChanged event)
    {
        Actor actor = event.getActor();
        recordEvent("animation_changed", obj(
            "actor", actorRef(actor),
            "animation", actor == null ? null : actor.getAnimation()
        ));
    }

    @Subscribe
    public void onStatChanged(StatChanged event)
    {
        recordEvent("stat_changed", obj(
            "skill", event.getSkill() == null ? null : event.getSkill().name().toLowerCase(Locale.ROOT),
            "xp", event.getXp(),
            "level", event.getLevel(),
            "boosted", event.getBoostedLevel()
        ));
    }

    @Subscribe
    public void onItemContainerChanged(ItemContainerChanged event)
    {
        ItemContainer container = event.getItemContainer();
        List<Map<String, Object>> items = container == null ? null : containerItems(container, 50);
        recordEvent("item_container_changed", obj(
            "container_id", event.getContainerId(),
            "item_count", container == null || container.getItems() == null ? 0 : container.getItems().length,
            "items", items
        ));
    }

    @Subscribe
    public void onMenuOptionClicked(MenuOptionClicked event)
    {
        recordEvent("menu_option_clicked", obj(
            "option", event.getMenuOption(),
            "target", event.getMenuTarget(),
            "action", event.getMenuAction() == null ? null : event.getMenuAction().name(),
            "id", event.getId(),
            "param0", event.getParam0(),
            "param1", event.getParam1(),
            "item_id", event.getItemId(),
            "item_op", event.getItemOp(),
            "widget_id", event.getWidgetId(),
            "action_param", event.getActionParam()
        ));
    }

    @Subscribe
    public void onChatMessage(ChatMessage event)
    {
        recordEvent("chat_message", obj(
            "type", event.getType() == null ? null : event.getType().name(),
            "name", event.getName(),
            "sender", event.getSender(),
            "message", event.getMessage()
        ));
    }

    private void publishSafely()
    {
        snapshotAttemptMs = System.currentTimeMillis();
        try
        {
            publishSnapshot();
        }
        catch (Throwable ex)
        {
            lastError = "snapshot: " + ex;
            log.debug("Vision Studio Bridge snapshot failed", ex);
        }
    }

    private void publishSnapshot()
    {
        long now = System.currentTimeMillis();
        long sequence = snapshotSequence + 1;
        String json = gson.toJson(buildSnapshot(now, sequence));
        snapshotJson.set(json);
        snapshotTimestampMs = now;
        snapshotSequence = sequence;
    }

    private Map<String, Object> buildSnapshot(long now, long sequence)
    {
        Map<String, Object> root = obj(
            "schema", 1,
            "plugin", PLUGIN_ID,
            "plugin_version", PLUGIN_VERSION,
            "sequence", sequence,
            "timestamp_ms", now
        );
        if (client == null)
        {
            root.put("error", "client_not_injected");
            return root;
        }

        GameState gameState = client.getGameState();
        root.put("game_state", gameState == null ? null : gameState.name());
        root.put("logged_in", gameState == GameState.LOGGED_IN);
        root.put("game_tick", client.getTickCount());
        root.put("game_cycle", client.getGameCycle());
        root.put("world", client.getWorld());
        root.put("revision", client.getRevision());
        root.put("fps", client.getFPS());
        root.put("top_level_interface_id", client.getTopLevelInterfaceId());
        root.put("canvas", canvasInfo());
        root.put("camera", cameraInfo());
        root.put("mouse", mouseInfo());
        root.put("player", localPlayerInfo());
        root.put("npcs", npcList());
        root.put("players", playerList());
        root.put("ground_items", groundItemList());
        root.put("skills", skillMap());
        root.put("inventory", containerItems(client.getItemContainer(InventoryID.INVENTORY), 64));
        root.put("equipment", containerItems(client.getItemContainer(InventoryID.EQUIPMENT), 64));
        root.put("menu", menuInfo());
        root.put("event_sequence", eventSequence);
        return root;
    }

    private Map<String, Object> canvasInfo()
    {
        Map<String, Object> canvas = obj(
            "width", client.getCanvasWidth(),
            "height", client.getCanvasHeight(),
            "viewport_width", client.getViewportWidth(),
            "viewport_height", client.getViewportHeight(),
            "viewport_x_offset", client.getViewportXOffset(),
            "viewport_y_offset", client.getViewportYOffset(),
            "scale", client.getScale()
        );
        try
        {
            Canvas component = client.getCanvas();
            if (component != null)
            {
                canvas.put("component_width", component.getWidth());
                canvas.put("component_height", component.getHeight());
                try
                {
                    java.awt.Point location = component.getLocationOnScreen();
                    canvas.put("screen_x", location.x);
                    canvas.put("screen_y", location.y);
                }
                catch (Throwable ex)
                {
                    canvas.put("screen_error", ex.getClass().getSimpleName());
                }
            }
        }
        catch (Throwable ex)
        {
            canvas.put("error", ex.getClass().getSimpleName());
        }
        return canvas;
    }

    private Map<String, Object> cameraInfo()
    {
        return obj(
            "x", client.getCameraX(),
            "y", client.getCameraY(),
            "z", client.getCameraZ(),
            "pitch", client.getCameraPitch(),
            "yaw", client.getCameraYaw(),
            "fp_x", client.getCameraFpX(),
            "fp_y", client.getCameraFpY(),
            "fp_z", client.getCameraFpZ()
        );
    }

    private Map<String, Object> mouseInfo()
    {
        net.runelite.api.Point mouse = client.getMouseCanvasPosition();
        return obj(
            "canvas_x", mouse == null ? null : mouse.getX(),
            "canvas_y", mouse == null ? null : mouse.getY(),
            "menu_open", client.isMenuOpen(),
            "menu_x", client.getMenuX(),
            "menu_y", client.getMenuY(),
            "menu_width", client.getMenuWidth(),
            "menu_height", client.getMenuHeight()
        );
    }

    private Map<String, Object> localPlayerInfo()
    {
        Player player = client.getLocalPlayer();
        if (player == null)
        {
            return null;
        }
        return obj(
            "name", player.getName(),
            "combat_level", player.getCombatLevel(),
            "world", worldPoint(player.getWorldLocation()),
            "local", localPoint(player.getLocalLocation()),
            "canvas", canvasPoint(player.getLocalLocation(), Math.max(0, player.getLogicalHeight() / 2)),
            "animation", player.getAnimation(),
            "pose_animation", player.getPoseAnimation(),
            "interacting", actorRef(player.getInteracting()),
            "health_ratio", player.getHealthRatio(),
            "health_scale", player.getHealthScale(),
            "is_dead", player.isDead(),
            "overhead_text", player.getOverheadText()
        );
    }

    private List<Map<String, Object>> npcList()
    {
        List<Map<String, Object>> result = new ArrayList<>();
        try
        {
            for (NPC npc : client.getNpcs())
            {
                if (npc == null)
                {
                    continue;
                }
                result.add(obj(
                    "index", npc.getIndex(),
                    "id", npc.getId(),
                    "name", npc.getName(),
                    "combat_level", npc.getCombatLevel(),
                    "world", worldPoint(npc.getWorldLocation()),
                    "local", localPoint(npc.getLocalLocation()),
                    "canvas", canvasPoint(npc.getLocalLocation(), Math.max(0, npc.getLogicalHeight() / 2)),
                    "animation", npc.getAnimation(),
                    "pose_animation", npc.getPoseAnimation(),
                    "interacting", actorRef(npc.getInteracting()),
                    "health_ratio", npc.getHealthRatio(),
                    "health_scale", npc.getHealthScale(),
                    "is_dead", npc.isDead(),
                    "overhead_text", npc.getOverheadText()
                ));
            }
        }
        catch (Throwable ex)
        {
            log.debug("Unable to list NPCs for bridge snapshot", ex);
        }
        return result;
    }

    private List<Map<String, Object>> playerList()
    {
        List<Map<String, Object>> result = new ArrayList<>();
        Player local = client.getLocalPlayer();
        try
        {
            for (Player player : client.getPlayers())
            {
                if (player == null || player == local)
                {
                    continue;
                }
                result.add(obj(
                    "name", player.getName(),
                    "combat_level", player.getCombatLevel(),
                    "world", worldPoint(player.getWorldLocation()),
                    "local", localPoint(player.getLocalLocation()),
                    "canvas", canvasPoint(player.getLocalLocation(), Math.max(0, player.getLogicalHeight() / 2)),
                    "animation", player.getAnimation(),
                    "interacting", actorRef(player.getInteracting()),
                    "health_ratio", player.getHealthRatio(),
                    "health_scale", player.getHealthScale(),
                    "is_dead", player.isDead()
                ));
                if (result.size() >= MAX_PLAYERS)
                {
                    break;
                }
            }
        }
        catch (Throwable ex)
        {
            log.debug("Unable to list players for bridge snapshot", ex);
        }
        return result;
    }

    private List<Map<String, Object>> groundItemList()
    {
        List<Map<String, Object>> result = new ArrayList<>();
        try
        {
            WorldView worldView = client.getTopLevelWorldView();
            if (worldView == null)
            {
                return result;
            }
            Scene scene = worldView.getScene();
            if (scene == null)
            {
                return result;
            }
            Tile[][][] tiles = scene.getTiles();
            int plane = client.getPlane();
            if (tiles == null || plane < 0 || plane >= tiles.length || tiles[plane] == null)
            {
                return result;
            }
            Tile[][] planeTiles = tiles[plane];
            for (Tile[] column : planeTiles)
            {
                if (column == null)
                {
                    continue;
                }
                for (Tile tile : column)
                {
                    if (tile == null)
                    {
                        continue;
                    }
                    List<TileItem> groundItems = tile.getGroundItems();
                    if (groundItems == null || groundItems.isEmpty())
                    {
                        continue;
                    }
                    for (TileItem item : groundItems)
                    {
                        if (item == null)
                        {
                            continue;
                        }
                        LocalPoint local = tile.getLocalLocation();
                        result.add(obj(
                            "id", item.getId(),
                            "quantity", item.getQuantity(),
                            "name", itemName(item.getId()),
                            "ownership", item.getOwnership(),
                            "visible_time", item.getVisibleTime(),
                            "despawn_time", item.getDespawnTime(),
                            "world", worldPoint(tile.getWorldLocation()),
                            "local", localPoint(local),
                            "canvas", canvasPoint(local, 0)
                        ));
                        if (result.size() >= MAX_GROUND_ITEMS)
                        {
                            return result;
                        }
                    }
                }
            }
        }
        catch (Throwable ex)
        {
            log.debug("Unable to list ground items for bridge snapshot", ex);
        }
        return result;
    }

    private Map<String, Object> skillMap()
    {
        Map<String, Object> skills = new LinkedHashMap<>();
        try
        {
            for (Skill skill : Skill.values())
            {
                if (skill == Skill.OVERALL)
                {
                    continue;
                }
                skills.put(skill.name().toLowerCase(Locale.ROOT), obj(
                    "xp", client.getSkillExperience(skill),
                    "level", client.getRealSkillLevel(skill),
                    "boosted", client.getBoostedSkillLevel(skill)
                ));
            }
        }
        catch (Throwable ex)
        {
            log.debug("Unable to read skills for bridge snapshot", ex);
        }
        return skills;
    }

    private List<Map<String, Object>> containerItems(ItemContainer container, int limit)
    {
        List<Map<String, Object>> result = new ArrayList<>();
        if (container == null)
        {
            return result;
        }
        Item[] items = container.getItems();
        if (items == null)
        {
            return result;
        }
        for (int slot = 0; slot < items.length && result.size() < limit; slot++)
        {
            Item item = items[slot];
            if (item == null || item.getId() <= 0)
            {
                continue;
            }
            result.add(obj(
                "slot", slot,
                "id", item.getId(),
                "quantity", item.getQuantity(),
                "name", itemName(item.getId())
            ));
        }
        return result;
    }

    private Map<String, Object> menuInfo()
    {
        List<Map<String, Object>> entries = new ArrayList<>();
        try
        {
            Menu menu = client.getMenu();
            if (menu != null && menu.getMenuEntries() != null)
            {
                for (MenuEntry entry : menu.getMenuEntries())
                {
                    if (entry == null)
                    {
                        continue;
                    }
                    entries.add(obj(
                        "option", entry.getOption(),
                        "target", entry.getTarget(),
                        "action", entry.getType() == null ? null : entry.getType().name(),
                        "identifier", entry.getIdentifier(),
                        "param0", entry.getParam0(),
                        "param1", entry.getParam1(),
                        "item_id", entry.getItemId(),
                        "item_op", entry.getItemOp(),
                        "is_item_op", entry.isItemOp(),
                        "world_view_id", entry.getWorldViewId(),
                        "deprioritized", entry.isDeprioritized(),
                        "force_left_click", entry.isForceLeftClick()
                    ));
                    if (entries.size() >= MAX_MENU_ENTRIES)
                    {
                        break;
                    }
                }
            }
        }
        catch (Throwable ex)
        {
            log.debug("Unable to read menu for bridge snapshot", ex);
        }
        return obj(
            "open", client.isMenuOpen(),
            "x", client.getMenuX(),
            "y", client.getMenuY(),
            "width", client.getMenuWidth(),
            "height", client.getMenuHeight(),
            "entries", entries
        );
    }

    private Map<String, Object> actorRef(Actor actor)
    {
        if (actor == null)
        {
            return null;
        }
        String kind = actor instanceof NPC ? "npc" : actor instanceof Player ? "player" : "actor";
        Map<String, Object> result = obj(
            "kind", kind,
            "name", actor.getName(),
            "combat_level", actor.getCombatLevel(),
            "world", worldPoint(actor.getWorldLocation()),
            "local", localPoint(actor.getLocalLocation()),
            "animation", actor.getAnimation(),
            "health_ratio", actor.getHealthRatio(),
            "health_scale", actor.getHealthScale(),
            "is_dead", actor.isDead()
        );
        if (actor instanceof NPC)
        {
            NPC npc = (NPC) actor;
            result.put("index", npc.getIndex());
            result.put("id", npc.getId());
        }
        return result;
    }

    private Map<String, Object> npcRef(NPC npc)
    {
        return obj(
            "index", npc.getIndex(),
            "id", npc.getId(),
            "name", npc.getName(),
            "combat_level", npc.getCombatLevel(),
            "world", worldPoint(npc.getWorldLocation()),
            "local", localPoint(npc.getLocalLocation()),
            "health_ratio", npc.getHealthRatio(),
            "health_scale", npc.getHealthScale(),
            "is_dead", npc.isDead()
        );
    }

    private Map<String, Object> canvasPoint(LocalPoint local, int height)
    {
        if (local == null)
        {
            return null;
        }
        try
        {
            net.runelite.api.Point point = Perspective.localToCanvas(client, local, height);
            if (point == null)
            {
                return null;
            }
            return obj("x", point.getX(), "y", point.getY());
        }
        catch (Throwable ex)
        {
            return null;
        }
    }

    private String itemName(int itemId)
    {
        if (itemId <= 0)
        {
            return null;
        }
        return itemNames.computeIfAbsent(itemId, id ->
        {
            try
            {
                ItemComposition definition = client.getItemDefinition(id);
                return definition == null ? null : definition.getName();
            }
            catch (Throwable ex)
            {
                return null;
            }
        });
    }

    private static Map<String, Object> worldPoint(WorldPoint point)
    {
        return point == null ? null : obj("x", point.getX(), "y", point.getY(), "plane", point.getPlane());
    }

    private static Map<String, Object> localPoint(LocalPoint point)
    {
        return point == null ? null : obj(
            "x", point.getX(),
            "y", point.getY(),
            "scene_x", point.getSceneX(),
            "scene_y", point.getSceneY()
        );
    }

    private void recordEvent(String type, Map<String, Object> fields)
    {
        synchronized (events)
        {
            long sequence = ++eventSequence;
            Map<String, Object> event = new LinkedHashMap<>();
            event.put("seq", sequence);
            event.put("type", type);
            event.put("timestamp_ms", System.currentTimeMillis());
            if (fields != null)
            {
                event.putAll(fields);
            }
            events.addLast(event);
            while (events.size() > MAX_EVENTS)
            {
                events.removeFirst();
            }
        }
    }

    private void handleHealth(HttpExchange exchange) throws IOException
    {
        if (!requireGet(exchange))
        {
            return;
        }
        Map<String, Object> body = obj(
            "ok", server != null,
            "plugin", PLUGIN_ID,
            "version", PLUGIN_VERSION,
            "port", boundPort,
            "sequence", snapshotSequence,
            "event_sequence", eventSequence,
            "snapshot_timestamp_ms", snapshotTimestampMs,
            "snapshot_age_ms", snapshotTimestampMs > 0
                ? System.currentTimeMillis() - snapshotTimestampMs : null,
            "snapshot_ready", snapshotJson.get() != null,
            "last_error", lastError
        );
        sendJson(exchange, 200, gson.toJson(body));
    }

    private void handleState(HttpExchange exchange) throws IOException
    {
        if (!requireGet(exchange))
        {
            return;
        }
        String json = snapshotJson.get();
        if (json == null)
        {
            sendJson(exchange, 503, gson.toJson(obj(
                "ok", false,
                "error", "snapshot_not_ready",
                "last_error", lastError
            )));
            return;
        }
        sendJson(exchange, 200, json);
    }

    private void handleEvents(HttpExchange exchange) throws IOException
    {
        if (!requireGet(exchange))
        {
            return;
        }
        long since = parseSince(exchange.getRequestURI().getRawQuery());
        List<Map<String, Object>> selected = new ArrayList<>();
        long latest;
        synchronized (events)
        {
            latest = eventSequence;
            for (Map<String, Object> event : events)
            {
                Object sequence = event.get("seq");
                if (sequence instanceof Number && ((Number) sequence).longValue() > since)
                {
                    selected.add(event);
                }
            }
        }
        sendJson(exchange, 200, gson.toJson(obj(
            "ok", true,
            "sequence", latest,
            "since", since,
            "events", selected
        )));
    }

    private static long parseSince(String rawQuery)
    {
        if (rawQuery == null)
        {
            return 0L;
        }
        for (String part : rawQuery.split("&"))
        {
            String[] pair = part.split("=", 2);
            if (pair.length == 2 && "since".equals(pair[0]))
            {
                try
                {
                    return Math.max(0L, Long.parseLong(pair[1]));
                }
                catch (NumberFormatException ex)
                {
                    return 0L;
                }
            }
        }
        return 0L;
    }

    private boolean requireGet(HttpExchange exchange) throws IOException
    {
        if ("GET".equalsIgnoreCase(exchange.getRequestMethod()))
        {
            return true;
        }
        exchange.getResponseHeaders().set("Allow", "GET");
        sendJson(exchange, 405, gson.toJson(obj("ok", false, "error", "method_not_allowed")));
        return false;
    }

    private static void sendJson(HttpExchange exchange, int status, String body) throws IOException
    {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
        exchange.getResponseHeaders().set("Cache-Control", "no-store");
        exchange.getResponseHeaders().set("X-Content-Type-Options", "nosniff");
        exchange.sendResponseHeaders(status, bytes.length);
        try (OutputStream output = exchange.getResponseBody())
        {
            output.write(bytes);
        }
    }

    private static Map<String, Object> obj(Object... pairs)
    {
        Map<String, Object> map = new LinkedHashMap<>();
        for (int index = 0; index + 1 < pairs.length; index += 2)
        {
            map.put(String.valueOf(pairs[index]), pairs[index + 1]);
        }
        return map;
    }
}

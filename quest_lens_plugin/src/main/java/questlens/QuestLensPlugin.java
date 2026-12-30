package questlens;

import com.google.inject.Provides;
import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import java.awt.Canvas;
import java.awt.Rectangle;
import java.awt.Shape;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;
import javax.inject.Inject;
import net.runelite.api.*;
import net.runelite.api.coords.LocalPoint;
import net.runelite.api.coords.WorldPoint;
import net.runelite.api.events.ClientTick;
import net.runelite.api.widgets.Widget;
import net.runelite.client.config.ConfigManager;
import net.runelite.client.eventbus.Subscribe;
import net.runelite.client.plugins.Plugin;
import net.runelite.client.plugins.PluginDescriptor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** Independent, read-only observation plugin. No combat or input dependencies. */
@PluginDescriptor(name = "Quest Lens", description = "Read-only scene and interface observations",
    tags = {"quest", "scene", "diagnostics"}, enabledByDefault = false, developerPlugin = true)
public final class QuestLensPlugin extends Plugin
{
    private static final Logger LOG = LoggerFactory.getLogger(QuestLensPlugin.class);
    private static final Gson JSON = new GsonBuilder().serializeNulls().create();
    private static final long PID = ProcessHandle.current().pid();

    @Inject private Client client;
    @Inject private QuestLensConfig config;

    private final AtomicReference<Map<String, Object>> pending = new AtomicReference<>();
    private ScheduledExecutorService writer;
    private Path output;
    private String session;
    private long sequence;
    private long lastSample;
    private long lastError;
    private volatile boolean running;

    @Provides
    QuestLensConfig provideConfig(ConfigManager manager) { return manager.getConfig(QuestLensConfig.class); }

    @Override
    protected void startUp() throws Exception
    {
        session = UUID.randomUUID().toString();
        sequence = 0;
        lastSample = 0;
        Path directory = Paths.get(System.getProperty("user.home"), ".runelite", "quest-lens");
        Files.createDirectories(directory);
        output = directory.resolve(PID + ".json");
        Files.deleteIfExists(output);
        pending.set(null);
        running = true;
        writer = Executors.newSingleThreadScheduledExecutor(r -> {
            Thread t = new Thread(r, "quest-lens-writer");
            t.setDaemon(true);
            return t;
        });
        writer.scheduleWithFixedDelay(this::flush, 0L, 50L, TimeUnit.MILLISECONDS);
    }

    @Override
    protected void shutDown() throws Exception
    {
        running = false;
        pending.set(null);
        if (writer != null)
        {
            writer.shutdownNow();
            if (!writer.awaitTermination(2, TimeUnit.SECONDS))
            {
                LOG.warn("Quest Lens writer did not terminate; stale file will expire");
                return;
            }
            writer = null;
        }
        if (output != null)
        {
            Files.deleteIfExists(output);
            Files.deleteIfExists(output.resolveSibling(output.getFileName() + ".tmp"));
        }
    }

    private void flush()
    {
        Map<String, Object> snapshot = pending.getAndSet(null);
        if (snapshot == null || !running) return;
        Path temp = null;
        try
        {
            byte[] bytes = JSON.toJson(snapshot).getBytes(StandardCharsets.UTF_8);
            temp = Files.createTempFile(output.getParent(), PID + "-", ".tmp");
            for (int attempt = 0; running && attempt < 4; attempt++)
            {
                try
                {
                    Files.write(temp, bytes);
                    if (!running || pending.get() != null && attempt > 0) return;
                    try
                    {
                        Files.move(temp, output, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
                    }
                    catch (AtomicMoveNotSupportedException e)
                    {
                        Files.move(temp, output, StandardCopyOption.REPLACE_EXISTING);
                    }
                    return;
                }
                catch (java.io.IOException e)
                {
                    if (attempt == 3 || pending.get() != null) throw e;
                    Thread.sleep(10L << attempt);
                }
            }
        }
        catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        catch (Exception e) { report(e); }
        finally
        {
            if (temp != null) try { Files.deleteIfExists(temp); }
            catch (java.io.IOException e) { report(e); }
        }
    }

    private synchronized void report(Throwable t)
    {
        long now = System.nanoTime();
        if (lastError == 0 || now - lastError > 30_000_000_000L)
        {
            lastError = now;
            LOG.warn("Quest Lens observation failed", t);
        }
    }

    @Subscribe
    public void onClientTick(ClientTick event)
    {
        if (!running) return;
        long start = System.nanoTime();
        int interval = Math.max(100, Math.min(2000, config.intervalMs()));
        if (lastSample != 0 && start - lastSample < interval * 1_000_000L) return;
        lastSample = start;
        Map<String, Object> root = row("plugin", "quest-lens", "version", 1, "pid", PID,
            "session", session, "sequence", ++sequence, "ts", System.currentTimeMillis(),
            "game_state", "UNKNOWN", "status", "unavailable");
        try
        {
            root.put("game_state", client.getGameState().name());
            root.put("tick", client.getTickCount());
            root.put("world_id", client.getWorld());
            if (client.getGameState() == GameState.LOGGED_IN) capture(root);
        }
        catch (RuntimeException | LinkageError e)
        {
            root.put("status", "unavailable");
            root.put("error", e.getClass().getSimpleName());
            report(e);
        }
        root.put("capture_finished_ts", System.currentTimeMillis());
        root.put("capture_ms", (System.nanoTime() - start) / 1_000_000.0);
        // All values below are detached primitives/arrays/maps, never game objects.
        pending.set(root);
    }

    private void capture(Map<String, Object> root)
    {
        Player player = client.getLocalPlayer();
        WorldView view = player == null ? null : player.getWorldView();
        if (player == null || view == null || !view.isTopLevel() || player.getWorldLocation() == null
            || player.getLocalLocation() == null) return;
        WorldPoint wp = player.getWorldLocation();
        LocalPoint lp = player.getLocalLocation();
        int plane = wp.getPlane(), radius = Math.max(6, Math.min(40, config.radius()));
        if (!view.isInstance() && (view.getBaseX() + lp.getSceneX() != wp.getX()
            || view.getBaseY() + lp.getSceneY() != wp.getY()))
        {
            root.put("error", "inconsistent_coordinates");
            root.put("status", "unavailable");
            return;
        }
        int width = client.getCanvasWidth(), height = client.getCanvasHeight();
        int[] viewport = {client.getViewportXOffset(), client.getViewportYOffset(),
            client.getViewportWidth(), client.getViewportHeight()};
        Object canvasScreen = null;
        try
        {
            Canvas canvas = client.getCanvas();
            if (canvas != null)
            {
                java.awt.Point p = canvas.getLocationOnScreen();
                canvasScreen = new int[]{p.x, p.y, canvas.getWidth(), canvas.getHeight()};
            }
        }
        catch (RuntimeException ignored) { }
        root.put("canvas", row("width", width, "height", height, "viewport", viewport,
            "physical_canvas", canvasScreen, "camera_yaw", client.getCameraYaw(), "camera_pitch", client.getCameraPitch()));
        root.put("player", row("name", clean(player.getName()), "world", point(wp), "scene",
            new int[]{lp.getSceneX(), lp.getSceneY()}, "animation", player.getAnimation()));
        root.put("target", optional(() -> {
            Object actor = player.getInteracting();
            if (!(actor instanceof NPC)) return row("npc_index", null);
            NPC npc = (NPC)actor;
            return row("npc_index", npc.getIndex(), "id", npc.getId(), "name", clean(npc.getName()));
        }));
        root.put("scene", row("base", new int[]{view.getBaseX(), view.getBaseY()}, "plane", plane,
            "instance", view.isInstance(), "radius", radius, "top_level", true, "world_view_id", view.getId()));

        List<Map<String, Object>> npcs = new ArrayList<>(), objects = new ArrayList<>(), items = new ArrayList<>();
        Counts counts = new Counts();
        IndexedObjectSet<? extends NPC> actors = view.npcs();
        if (actors != null)
        {
            for (NPC npc : actors)
            {
                if (npc == null) continue;
                try
                {
                    WorldPoint n = npc.getWorldLocation();
                    if (!near(n, wp, radius)) { counts.npcOutside++; continue; }
                    counts.npcInScope++;
                    Map<String, Object> entity = row("id", npc.getId(), "index", npc.getIndex(),
                        "world", point(n), "name", clean(npc.getName()), "animation", npc.getAnimation(),
                        "dead", npc.isDead(), "actions", Collections.emptyList());
                    try
                    {
                        NPCComposition base = npc.getComposition(), active = npc.getTransformedComposition();
                        NPCComposition comp = active != null ? active : base;
                        String name = comp == null ? null : clean(comp.getName());
                        
                        if (name != null) entity.put("name", name);
                        List<String> actions = comp == null ? Collections.emptyList() : ops(comp.getOps());
                        entity.put("actions", actions);
                        entity.put("definition", comp == null ? "missing" : active != null ? "active" : "base");
                        if (base != null)
                        {
                            entity.put("base_name", clean(base.getName()));
                            entity.put("base_actions", ops(base.getOps()));
                        }
                    }
                    catch (RuntimeException | LinkageError e) { entity.put("definition", "error"); counts.definitionErrors++; }
                    try
                    {
                        entity.put("projection", projection(npc.getConvexHull(), npc.getCanvasTilePoly(), viewport));
                        net.runelite.api.Point m = npc.getMinimapLocation();
                        entity.put("minimap", m == null ? null : new int[]{m.getX(), m.getY()});
                    }
                    catch (RuntimeException | LinkageError e) { counts.projectionErrors++; }
                    npcs.add(entity);
                }
                catch (RuntimeException | LinkageError e) { counts.npcErrors++; }
            }
        }

        Scene scene = view.getScene();
        Tile[][][] tiles = scene == null ? null : scene.getTiles();
        Tile[][] level = tiles != null && plane >= 0 && plane < tiles.length ? tiles[plane] : null;
        if (level != null)
        {
            // Identity dedupe suppresses repeated references to multi-tile game objects.
            Set<TileObject> seen = Collections.newSetFromMap(new IdentityHashMap<>());
            for (int x = Math.max(0, lp.getSceneX() - radius); x <= Math.min(level.length - 1, lp.getSceneX() + radius); x++)
            {
                Tile[] column = level[x];
                if (column == null) continue;
                for (int y = Math.max(0, lp.getSceneY() - radius); y <= Math.min(column.length - 1, lp.getSceneY() + radius); y++)
                {
                    counts.tilesExamined++;
                    Tile tile = column[y];
                    if (tile == null) continue;
                    counts.tilesPresent++;
                    try
                    {
                        GameObject[] game = tile.getGameObjects();
                        if (game != null) for (GameObject o : game) addObject(o, "game", x, y, seen, objects, counts, viewport);
                        addObject(tile.getWallObject(), "wall", x, y, seen, objects, counts, viewport);
                        addObject(tile.getDecorativeObject(), "decor", x, y, seen, objects, counts, viewport);
                        addObject(tile.getGroundObject(), "ground", x, y, seen, objects, counts, viewport);
                        List<TileItem> drops = tile.getGroundItems();
                        if (drops != null) for (TileItem item : drops)
                        {
                            if (item == null) continue;
                            Map<String, Object> entry = row("id", item.getId(), "quantity", item.getQuantity(),
                                "world", point(tile.getWorldLocation()), "scene", new int[]{x,y});
                            itemName(entry, item.getId());
                            try { entry.put("projection", projection(null,
                                Perspective.getCanvasTilePoly(client, tile.getLocalLocation()), viewport)); }
                            catch (RuntimeException | LinkageError e) { counts.projectionErrors++; }
                            items.add(entry);
                        }
                    }
                    catch (RuntimeException | LinkageError e) { counts.tileErrors++; }
                }
            }
        }
        root.put("npcs", npcs);
        root.put("objects", objects);
        root.put("ground_items", items);
        root.put("coverage", row("npc_source_available", actors != null, "tile_source_available", level != null,
            "npc_in_scope", counts.npcInScope, "npc_exported", npcs.size(), "npc_outside", counts.npcOutside,
            "npc_errors", counts.npcErrors, "object_unique", counts.objectUnique, "object_exported", objects.size(),
            "object_errors", counts.objectErrors, "object_duplicate_refs", counts.duplicates,
            "tiles_examined", counts.tilesExamined, "tiles_present", counts.tilesPresent, "tile_errors", counts.tileErrors,
            "definition_errors", counts.definitionErrors, "projection_errors", counts.projectionErrors,
            "unnamed_objects", objects.stream().filter(r -> r.get("name") == null).count(),
            "objects_without_active_actions", objects.stream().filter(r -> r.get("actions") == null || Collections.emptyList().equals(r.get("actions"))).count(),
            "category_filter", false, "visible_only", false, "row_cap", null));
        root.put("collision", optional(() -> collision(view, plane, level)));
        root.put("inventory", optional(this::inventory));
        root.put("menu", optional(this::menu));
        Map<String,Object> ui = row("top_level", optional(() -> client.getTopLevelInterfaceId()),
            "selection", optional(() -> {
                Widget selected = client.getSelectedWidget();
                if (selected == null) return row("active", false);
                return row("active", true, "id", selected.getId(), "index", selected.getIndex(),
                    "item_id", selected.getItemId());
            }));
        root.put("interface", ui);
        root.put("dialogue", optional(() -> dialogue(ui)));
        root.put("varbits", optional(this::varbits));
        root.put("status", actors != null && level != null && counts.npcErrors == 0 && counts.objectErrors == 0
            && counts.tileErrors == 0 ? "ok" : "partial");
    }

    private void addObject(TileObject object, String kind, int x, int y, Set<TileObject> seen,
        List<Map<String, Object>> out, Counts counts, int[] viewport)
    {
        if (object == null) return;
        if (!seen.add(object)) { counts.duplicates++; return; }
        counts.objectUnique++;
        Map<String, Object> entity = row("kind", kind, "observed_scene_tile", new int[]{x,y},
            "name", null, "actions", null, "definition", "missing", "projection", null);
        try
        {
            int id = object.getId();
            entity.put("id", id);
            entity.put("world", point(object.getWorldLocation()));
            ObjectComposition base = client.getObjectDefinition(id);
            if (base != null)
            {
                entity.put("base_name", clean(base.getName()));
                entity.put("base_actions", ops(base.getOps()));
                ObjectComposition active = base;
                int[] transforms = base.getImpostorIds();
                if (transforms != null && transforms.length > 0)
                {
                    // A null active definition is an observation, not proof of the base action.
                    active = base.getImpostor();
                }
                if (active != null)
                {
                    entity.put("definition", active == base ? "base" : "transformed");
                    entity.put("active_id", active.getId());
                    entity.put("name", clean(active.getName()));
                    entity.put("actions", ops(active.getOps()));
                    entity.put("size", new int[]{active.getSizeX(), active.getSizeY()});
                }
                else entity.put("definition", "inactive_transform");
            }
        }
        catch (RuntimeException | LinkageError e)
        {
            counts.definitionErrors++;
            entity.put("definition", "error");
            entity.put("name", null);
            entity.put("actions", null);
        }
        try
        {
            Shape shape = object.getClickbox();
            if (shape == null && object instanceof GameObject) shape = ((GameObject) object).getConvexHull();
            if (shape == null && object instanceof WallObject) shape = ((WallObject) object).getConvexHull();
            if (shape == null && object instanceof DecorativeObject) shape = ((DecorativeObject) object).getConvexHull();
            if (shape == null && object instanceof GroundObject) shape = ((GroundObject) object).getConvexHull();
            entity.put("projection", projection(shape, object.getCanvasTilePoly(), viewport));
        }
        catch (RuntimeException | LinkageError e) { counts.projectionErrors++; }
        if (!entity.containsKey("id") || entity.get("world") == null) counts.objectErrors++;
        out.add(entity);
    }

    private static Object collision(WorldView view, int plane, Tile[][] level)
    {
        CollisionData[] maps = view.getCollisionMaps();
        if (maps == null || plane < 0 || plane >= maps.length || maps[plane] == null) return null;
        int[][] flags = maps[plane].getFlags();
        if (flags == null || flags.length == 0 || flags[0] == null || flags[0].length == 0) return null;
        int w = flags.length, h = flags[0].length;
        if (w > 256 || h > 256) return null;
        ByteBuffer bytes = ByteBuffer.allocate(w*h*4).order(ByteOrder.LITTLE_ENDIAN);
        byte[] present = new byte[(w*h+7)/8];
        for (int y=0; y<h; y++) for (int x=0; x<w; x++)
        {
            boolean valid = flags[x] != null && y < flags[x].length && level != null
                && x < level.length && level[x] != null && y < level[x].length && level[x][y] != null;
            int i = y*w+x;
            bytes.putInt(valid ? flags[x][y] : -1);
            if (valid) present[i/8] |= (byte)(1 << (i%8));
        }
        return row("base", new int[]{view.getBaseX(),view.getBaseY()}, "plane", plane, "w", w, "h", h,
            "encoding", "u32le-yx", "flags", Base64.getEncoder().encodeToString(bytes.array()),
            "present", Base64.getEncoder().encodeToString(present));
    }

    private Object inventory()
    {
        ItemContainer container = client.getItemContainer(InventoryID.INVENTORY);
        Item[] contents = container == null ? null : container.getItems();
        if (contents == null) return null;
        List<Map<String, Object>> slots = new ArrayList<>();
        for (int i=0; i<contents.length; i++)
        {
            Item item = contents[i];
            if (item == null || item.getId() < 0 || item.getQuantity() <= 0) continue;
            Map<String, Object> slot = row("slot", i, "id", item.getId(), "quantity", item.getQuantity());
            itemName(slot, item.getId());
            slots.add(slot);
        }
        return row("capacity", 28, "source_length", contents.length, "occupied", slots);
    }

    private void itemName(Map<String, Object> row, int id)
    {
        try
        {
            ItemComposition comp = client.getItemDefinition(id);
            row.put("name", comp == null ? null : clean(comp.getName()));
        }
        catch (RuntimeException | LinkageError e) { row.put("name", null); }
    }

    private Object menu()
    {
        if (!client.isMenuOpen()) return row("open", false, "entries", Collections.emptyList());
        Menu menu = client.getMenu();
        if (menu == null || menu.getMenuEntries() == null) return row("open", true, "entries", null);
        List<Map<String,Object>> entries = new ArrayList<>();
        for (MenuEntry entry : menu.getMenuEntries())
        {
            if (entry == null) continue;
            entries.add(row("option", clean(entry.getOption()), "target", clean(entry.getTarget()),
                "identifier", entry.getIdentifier(), "type", entry.getType() == null ? null : entry.getType().name(),
                "param0", entry.getParam0(), "param1", entry.getParam1(), "world_view_id", entry.getWorldViewId()));
        }
        return row("open", true, "bounds", new int[]{menu.getMenuX(),menu.getMenuY(),menu.getMenuWidth(),menu.getMenuHeight()},
            "entries", entries, "order", "api-bottom-to-top");
    }

    private Object optional(java.util.function.Supplier<Object> observer)
    {
        try { return observer.get(); }
        catch (RuntimeException | LinkageError e) { report(e); return null; }
    }

    private Object varbits()
    {
        Map<String,Object> values = new LinkedHashMap<>();
        Set<Integer> requested = new LinkedHashSet<>();
        for (String part : config.varbitIds().split(","))
        {
            try
            {
                int id = Integer.parseInt(part.trim());
                if (id >= 0) requested.add(id);
            }
            catch (NumberFormatException ignored) { }
        }
        int n = 0;
        for (int id : requested)
        {
            if (++n > 64) break;
            try { values.put(Integer.toString(id), client.getVarbitValue(id)); }
            catch (RuntimeException | LinkageError e) { values.put(Integer.toString(id), null); }
        }
        return row("values", values, "requested_count", requested.size(), "truncated", requested.size() > 64);
    }

    private Object dialogue(Map<String,Object> ui)
    {
        Set<Integer> groups = new HashSet<>();
        for (String part : config.dialogueGroups().split(","))
        {
            try { groups.add(Integer.parseInt(part.trim())); } catch (NumberFormatException ignored) { }
        }

        Widget[] roots = client.getWidgetRoots();
        if (roots == null) return row("status", "unavailable");
        List<Map<String,Object>> rows = new ArrayList<>();
        Set<Widget> seen = Collections.newSetFromMap(new IdentityHashMap<>());
        Set<Integer> visible = new TreeSet<>();
        List<Map<String,Object>> notices = new ArrayList<>();
        for (Widget root : roots) walkWidgets(root, groups, seen, rows, visible, notices);
        ui.put("visible_groups", visible);
        ui.put("world_map", visible.contains(595));
        ui.put("quest_reward", visible.contains(153));
        ui.put("level_up", visible.contains(233));
        ui.put("notices", notices);
        if (groups.isEmpty()) return row("status", "disabled");
        return row("status", "ok", "groups", new TreeSet<>(groups), "widgets", rows);
    }

    private void walkWidgets(Widget w, Set<Integer> groups, Set<Widget> seen, List<Map<String,Object>> rows,
        Set<Integer> visible, List<Map<String,Object>> notices)
    {
        if (w == null || !seen.add(w) || w.isHidden()) return;
        int group = w.getId() >>> 16;
        visible.add(group);
        if (!groups.isEmpty() && (group == 153 || group == 233) && notices.size() < 24)
        {
            String text = clean(w.getText());
            if (text != null) notices.add(row("id", w.getId(), "text", text.substring(0, Math.min(300, text.length()))));
        }
        if (groups.contains(group))
        {
            String text = clean(w.getText());
            if (text != null) rows.add(row("id", w.getId(), "index", w.getIndex(), "text", text, "bounds", rect(w.getBounds())));
        }
        Widget[][] children = {w.getDynamicChildren(),w.getStaticChildren(),w.getNestedChildren()};
        for (Widget[] list : children) if (list != null) for (Widget child : list) walkWidgets(child, groups, seen, rows, visible, notices);
    }

    private static Object projection(Shape shape, Shape tile, int[] viewport)
    {
        Rectangle b = shape == null ? null : shape.getBounds();
        Rectangle v = new Rectangle(viewport[0],viewport[1],viewport[2],viewport[3]);
        Rectangle clipped = b == null ? null : b.intersection(v);
        return row("bounds", rect(b), "viewport_intersection", rect(clipped),
            "tile_bounds", rect(tile == null ? null : tile.getBounds()), "occlusion", "unknown");
    }

    private static int[] rect(Rectangle b)
    { return b == null || b.width <= 0 || b.height <= 0 ? null : new int[]{b.x,b.y,b.width,b.height}; }
    private static int[] point(WorldPoint p)
    { return p == null ? null : new int[]{p.getX(),p.getY(),p.getPlane()}; }
    private static boolean near(WorldPoint p, WorldPoint q, int r)
    { return p != null && p.getPlane() == q.getPlane() && Math.max(Math.abs(p.getX()-q.getX()),Math.abs(p.getY()-q.getY())) <= r; }
    private static String clean(String s)
    {
        if (s == null) return null;
        String t = s.replaceAll("<[^>]*>", "").trim();
        return t.isEmpty() || "null".equalsIgnoreCase(t) ? null : t;
    }
    private static List<String> ops(EntityOps ops)
    {
        if (ops == null) return Collections.emptyList();
        List<String> result = new ArrayList<>();
        for (int i=0; i<12; i++)
        {
            String value;
            try { value = clean(ops.getOp(i)); }
            catch (RuntimeException e) { break; }
            if (value != null) result.add(value);
        }
        return result;
    }
    private static Map<String,Object> row(Object... pairs)
    {
        Map<String,Object> m = new LinkedHashMap<>();
        for (int i=0; i<pairs.length; i+=2) m.put((String)pairs[i], pairs[i+1]);
        return m;
    }
    private static final class Counts
    {
        int npcOutside, npcInScope, npcErrors, objectUnique, objectErrors, duplicates,
            tilesExamined, tilesPresent, tileErrors, definitionErrors, projectionErrors;
    }
}

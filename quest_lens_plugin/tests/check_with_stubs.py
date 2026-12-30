"""JDK-only compile and collector smoke using hand-written API doubles.

These minimal signatures model the API calls in QuestLensPlugin. They are not
RuneLite runtime jars and do not validate compatibility with an installed client.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        src = root / "src"

        def put(package, name, body):
            f = src / package.replace(".", "/") / (name + ".java")
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("package " + package + ";\n" + body, encoding="utf-8")

        for package, name, args in [
            ("javax.inject", "Inject", ""),
            ("com.google.inject", "Provides", ""),
            ("net.runelite.client.eventbus", "Subscribe", ""),
            (
                "net.runelite.client.plugins",
                "PluginDescriptor",
                "String name(); String description(); String[] tags(); boolean enabledByDefault(); boolean developerPlugin();",
            ),
            ("net.runelite.client.config", "ConfigGroup", "String value();"),
            (
                "net.runelite.client.config",
                "ConfigItem",
                "String keyName(); String name(); String description(); int position();",
            ),
            ("net.runelite.client.config", "Range", "int min(); int max();"),
        ]:
            put(package, name, f"public @interface {name} {{ {args} }}")
        put("net.runelite.client.config", "Config", "public interface Config {}")
        put(
            "net.runelite.client.config",
            "ConfigManager",
            "public class ConfigManager { public <T> T getConfig(Class<T> c) {return null;} }",
        )
        put(
            "net.runelite.client.plugins",
            "Plugin",
            "public class Plugin {protected void startUp() throws Exception {} protected void shutDown() throws Exception {}}",
        )
        put(
            "com.google.gson",
            "Gson",
            "public class Gson {public String toJson(Object o) {return o.toString();}}",
        )
        put(
            "com.google.gson",
            "GsonBuilder",
            "public class GsonBuilder {public GsonBuilder serializeNulls(){return this;} public Gson create(){return new Gson();}}",
        )
        put(
            "org.slf4j",
            "Logger",
            "public interface Logger {default void warn(String s){} default void warn(String s, Throwable t) {}}",
        )
        put(
            "org.slf4j",
            "LoggerFactory",
            "public class LoggerFactory {public static Logger getLogger(Class<?> c){return new Logger(){};}}",
        )
        put("net.runelite.api.events", "ClientTick", "public class ClientTick {}")
        put(
            "net.runelite.api.coords",
            "LocalPoint",
            "public class LocalPoint {public int getSceneX(){return 1;} public int getSceneY(){return 1;}}",
        )
        put(
            "net.runelite.api.coords",
            "WorldPoint",
            "public class WorldPoint {public int getX(){return 101;} public int getY(){return 101;} public int getPlane(){return 0;}}",
        )
        p = "net.runelite.api"
        put(p, "GameState", "public enum GameState { LOGGED_IN }")
        put(p, "InventoryID", "public enum InventoryID { INVENTORY }")
        put(p, "MenuAction", "public enum MenuAction { NPC_FIRST_OPTION }")
        put(
            p,
            "Point",
            "public class Point {public int getX(){return 0;} public int getY(){return 0;}}",
        )
        put(
            p,
            "EntityOps",
            'public class EntityOps {public String getOp(int i){return i==0?"Pull":null;}}',
        )
        put(
            p,
            "Item",
            "public class Item {public int getId(){return 1;} public int getQuantity(){return 1;}}",
        )
        put(p, "TileItem", "public class TileItem extends Item {}")
        put(
            p,
            "ItemComposition",
            'public class ItemComposition {public String getName(){return "Test Item";}}',
        )
        put(
            p,
            "ItemContainer",
            "public class ItemContainer {public Item[] getItems(){return new Item[]{new Item()};}}",
        )
        put(
            p,
            "ObjectComposition",
            """public class ObjectComposition {
            public String getName(){return null;} public EntityOps getOps(){return null;}
            public int getId(){return 7;} public int getSizeX(){return 1;} public int getSizeY(){return 1;}
            public int[] getImpostorIds(){return new int[]{8};}
            public ObjectComposition getImpostor(){return new ObjectComposition(){
                public int getId(){return 8;} public String getName(){return "Test Lever";}
                public EntityOps getOps(){return new EntityOps();}
            };}
        }""",
        )
        put(
            p,
            "NPCComposition",
            """public class NPCComposition {public String getName(){return "Guide";} public EntityOps getOps(){return new EntityOps();}}""",
        )
        put(
            p,
            "NPC",
            """import java.awt.*; import net.runelite.api.coords.*;
            public class NPC { public int getId(){return 1;} public int getIndex(){return 2;}
            public WorldPoint getWorldLocation(){return new WorldPoint();} public String getName(){return "Guide";}
            public int getAnimation(){return -1;} public boolean isDead(){return false;}
            public NPCComposition getComposition(){return new NPCComposition();}
            public NPCComposition getTransformedComposition(){return null;}
            public Shape getConvexHull(){return null;} public Polygon getCanvasTilePoly(){return null;}
            public Point getMinimapLocation(){return null;} }""",
        )
        put(
            p,
            "Player",
            """import net.runelite.api.coords.*;
            public class Player { public NPC getInteracting(){return new NPC();} public WorldView getWorldView(){return new WorldView();}
            public WorldPoint getWorldLocation(){return new WorldPoint();}
            public LocalPoint getLocalLocation(){return new LocalPoint();}
            public String getName(){return "Test";} public int getAnimation(){return -1;} }""",
        )
        put(
            p,
            "IndexedObjectSet",
            "public class IndexedObjectSet<T> extends java.util.ArrayList<T> {}",
        )
        put(
            p,
            "CollisionData",
            "public class CollisionData {public int[][] getFlags(){return new int[3][3];}}",
        )
        put(
            p,
            "TileObject",
            """import java.awt.*; import net.runelite.api.coords.*;
            public class TileObject {public int getId(){return 7;} public WorldPoint getWorldLocation(){return new WorldPoint();}
            public Shape getClickbox(){return null;} public Polygon getCanvasTilePoly(){return null;}}""",
        )
        for cls in ("GameObject", "WallObject", "DecorativeObject", "GroundObject"):
            put(
                p,
                cls,
                f"public class {cls} extends TileObject {{public java.awt.Shape getConvexHull(){{return null;}}}}",
            )
        put(
            p,
            "Tile",
            """import net.runelite.api.coords.*; import java.util.*;
            public class Tile { private final GameObject obj = new GameObject();
            public GameObject[] getGameObjects(){return new GameObject[]{obj,obj};}
            public WallObject getWallObject(){return new WallObject();}
            public DecorativeObject getDecorativeObject(){return new DecorativeObject();}
            public GroundObject getGroundObject(){return new GroundObject();}
            public List<TileItem> getGroundItems(){return Arrays.asList(new TileItem());}
            public WorldPoint getWorldLocation(){return new WorldPoint();}
            public LocalPoint getLocalLocation(){return new LocalPoint();} }""",
        )
        put(
            p,
            "Scene",
            "public class Scene {public Tile[][][] getTiles(){Tile[][][] t=new Tile[1][3][3]; t[0][1][1]=new Tile(); return t;}}",
        )
        put(
            p,
            "WorldView",
            """public class WorldView {public int getBaseX(){return 100;} public int getBaseY(){return 100;}
            public int getId(){return 0;} public boolean isTopLevel(){return true;} public boolean isInstance(){return false;}
            public IndexedObjectSet<NPC> npcs(){IndexedObjectSet<NPC> n=new IndexedObjectSet<>(); n.add(new NPC());return n;}
            public Scene getScene(){return new Scene();} public CollisionData[] getCollisionMaps(){return new CollisionData[]{new CollisionData()};}}""",
        )
        put(
            p,
            "Perspective",
            "public class Perspective {public static java.awt.Polygon getCanvasTilePoly(Client c, net.runelite.api.coords.LocalPoint l){return null;}}",
        )
        put(
            p,
            "MenuEntry",
            """public class MenuEntry {public String getOption(){return "Talk-to";} public String getTarget(){return "Guide";}
            public int getIdentifier(){return 2;} public int getParam0(){return 0;} public int getParam1(){return 0;}
            public MenuAction getType(){return MenuAction.NPC_FIRST_OPTION;} public int getWorldViewId(){return 0;} }""",
        )
        put(
            p,
            "Menu",
            """public class Menu {public MenuEntry[] getMenuEntries(){return new MenuEntry[]{new MenuEntry()};}
            public int getMenuX(){return 0;} public int getMenuY(){return 0;} public int getMenuWidth(){return 10;}
            public int getMenuHeight(){return 10;}}""",
        )
        put(
            "net.runelite.api.widgets",
            "Widget",
            """public class Widget { public int getItemId(){return 7;}public boolean isHidden(){return false;}
            public int getId(){return 193<<16;} public int getIndex(){return 0;} public String getText(){return "Hello";}
            public java.awt.Rectangle getBounds(){return new java.awt.Rectangle(0,0,10,10);}
            public Widget[] getDynamicChildren(){return null;} public Widget[] getStaticChildren(){return null;}
            public Widget[] getNestedChildren(){return null;}}""",
        )
        put(
            p,
            "Client",
            """import java.awt.Canvas; import net.runelite.api.widgets.Widget;
            public class Client {public int getTopLevelInterfaceId(){return 548;} public Widget getSelectedWidget(){return new Widget();}public GameState getGameState(){return GameState.LOGGED_IN;} public int getTickCount(){return 1;}
            public int getWorld(){return 1;} public Player getLocalPlayer(){return new Player();}
            public int getCanvasWidth(){return 765;} public int getCanvasHeight(){return 503;} public Canvas getCanvas(){return null;}
            public int getViewportXOffset(){return 0;} public int getViewportYOffset(){return 0;}
            public int getViewportWidth(){return 500;} public int getViewportHeight(){return 300;}
            public int getCameraYaw(){return 0;} public int getCameraPitch(){return 0;}
            public ObjectComposition getObjectDefinition(int i){return new ObjectComposition();}
            public ItemContainer getItemContainer(InventoryID i){return new ItemContainer();}
            public ItemComposition getItemDefinition(int i){return new ItemComposition();}
            public boolean isMenuOpen(){return true;} public Menu getMenu(){return new Menu();}
            public Widget[] getWidgetRoots(){return new Widget[]{new Widget(),new Widget(){public int getId(){return 595<<16;}}, new Widget(){public int getId(){return 153<<16;}}};} public int getVarbitValue(int i){return 1;} }""",
        )
        put(
            "questlens",
            "CollectorCheck",
            """import java.util.*; import java.lang.reflect.*; import net.runelite.api.*;
            public class CollectorCheck {
                static void put(QuestLensPlugin p,String key,Object value) throws Exception {
                    Field f=QuestLensPlugin.class.getDeclaredField(key); f.setAccessible(true); f.set(p,value);
                }
                public static void main(String[] args) throws Exception {
                    QuestLensPlugin p=new QuestLensPlugin();
                    put(p,"client",new Client()); put(p,"config",new QuestLensConfig(){});
                    Method m=QuestLensPlugin.class.getDeclaredMethod("capture",Map.class); m.setAccessible(true);
                    Map<String,Object> s=new HashMap<>(); m.invoke(p,s);
                    Map<?,?> ui=(Map<?,?>)s.get("interface");
                    if(!Boolean.TRUE.equals(ui.get("world_map")) || !Boolean.TRUE.equals(ui.get("quest_reward"))
                        || !Integer.valueOf(7).equals(((Map<?,?>)ui.get("selection")).get("item_id"))
                        || !Integer.valueOf(2).equals(((Map<?,?>)s.get("target")).get("npc_index"))
                        || ((List<?>)((Map<?,?>)s.get("dialogue")).get("widgets")).size()!=1) throw new AssertionError(s);
                    List<?> rows=(List<?>)s.get("objects");
                    if(rows.size()!=4||!"ok".equals(s.get("status"))) throw new AssertionError(s);
                    for(Object o:rows) {
                        Map<?,?> r=(Map<?,?>)o;
                        if(!"transformed".equals(r.get("definition")) || !"Test Lever".equals(r.get("name"))
                            || !Integer.valueOf(8).equals(r.get("active_id"))) throw new AssertionError(r);
                        Map<?,?> pr=(Map<?,?>)r.get("projection");
                        if(pr.get("bounds")!=null) throw new AssertionError(pr);
                    }
                    Map<?,?> coverage=(Map<?,?>)s.get("coverage");
                    if(!Integer.valueOf(1).equals(coverage.get("object_duplicate_refs"))) throw new AssertionError(coverage);
                    if(((List<?>)s.get("npcs")).size()!=1 || s.get("collision")==null) throw new AssertionError(s);
                    System.out.println("Java stub collector: transformed, off-screen, four slot kinds, identity dedupe, NPC and collision passed");
                }
            }""",
        )
        classes = root / "classes"
        classes.mkdir()
        args = [
            *map(str, src.rglob("*.java")),
            *map(str, (ROOT / "src/main/java").rglob("*.java")),
        ]
        compiler = (
            ["javac"]
            if sys.platform == "win32"
            else ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main"]
        )
        subprocess.run(
            [*compiler, "-source", "11", "-target", "11", "-d", str(classes), *args],
            check=True,
        )
        subprocess.run(
            ["java", "-cp", str(classes), "questlens.CollectorCheck"], check=True
        )


if __name__ == "__main__":
    run()

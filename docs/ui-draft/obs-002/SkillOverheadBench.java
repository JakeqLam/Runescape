package targetlens;

import java.lang.reflect.*;
import java.util.*;
import net.runelite.api.*;

public class SkillOverheadBench
{
    static Object proxy(Class<?> iface, InvocationHandler h)
    {
        return Proxy.newProxyInstance(iface.getClassLoader(), new Class<?>[]{iface}, h);
    }

    public static void main(String[] args) throws Exception
    {
        TargetLensPlugin plugin = new TargetLensPlugin();
        Client client = (Client) proxy(Client.class, (p, m, a) -> {
            String n = m.getName();
            if (n.equals("getSkillExperience")) {
                Skill skill = (Skill) a[0];
                return skill.ordinal() * 1000 + 123;
            }
            if (n.equals("getRealSkillLevel")) return 50;
            if (n.equals("getBoostedSkillLevel")) return 49;
            Class<?> rt = m.getReturnType();
            if (rt == int.class) return 0;
            if (rt == long.class) return 0L;
            if (rt == boolean.class) return false;
            return null;
        });
        Player player = (Player) proxy(Player.class, (p, m, a) -> {
            if (m.getName().equals("getName")) return "BenchPlayer";
            Class<?> rt = m.getReturnType();
            if (rt == int.class) return 0;
            if (rt == boolean.class) return false;
            return null;
        });
        Field clientField = TargetLensPlugin.class.getDeclaredField("client");
        clientField.setAccessible(true);
        clientField.set(plugin, client);
        Field cachedAt = TargetLensPlugin.class.getDeclaredField("cachedSkillsAtMs");
        cachedAt.setAccessible(true);
        Field lastNs = TargetLensPlugin.class.getDeclaredField("lastSkillsNs");
        lastNs.setAccessible(true);
        Method captureSkills = TargetLensPlugin.class.getDeclaredMethod("captureSkills", TargetLensPlugin.Snapshot.class, Player.class);
        captureSkills.setAccessible(true);
        Method buildJson = TargetLensPlugin.class.getDeclaredMethod("buildJson", TargetLensPlugin.Snapshot.class);
        buildJson.setAccessible(true);

        // Warmup
        for (int i = 0; i < 300; i++) {
            cachedAt.setLong(plugin, 0L);
            lastNs.setLong(plugin, 0L);
            TargetLensPlugin.Snapshot snap = new TargetLensPlugin.Snapshot();
            captureSkills.invoke(plugin, snap, player);
            if (i == 299) {
                snap.ts = System.currentTimeMillis();
                snap.gameState = "LOGGED_IN";
                snap.canvasW = 765;
                snap.canvasH = 503;
                buildJson.invoke(plugin, snap);
            }
        }

        // Cold refresh path (once after startup/player change/1s expiry)
        cachedAt.setLong(plugin, 0L);
        lastNs.setLong(plugin, 0L);
        TargetLensPlugin.Snapshot coldSnap = new TargetLensPlugin.Snapshot();
        long t0 = System.nanoTime();
        captureSkills.invoke(plugin, coldSnap, player);
        long coldNs = System.nanoTime() - t0;
        int skillCount = coldSnap.skills.size();
        System.out.println("skill_count=" + skillCount);
        System.out.println("cold_refresh_ns=" + coldNs + " (" + String.format(Locale.ROOT, "%.2f", coldNs / 1000.0) + " us)");

        // Refresh path repeated
        int refreshIters = 5000;
        long refreshTotal = 0L;
        long tStart = System.nanoTime();
        for (int i = 0; i < refreshIters; i++) {
            cachedAt.setLong(plugin, 0L);
            lastNs.setLong(plugin, 0L);
            TargetLensPlugin.Snapshot snap = new TargetLensPlugin.Snapshot();
            long a = System.nanoTime();
            captureSkills.invoke(plugin, snap, player);
            refreshTotal += System.nanoTime() - a;
        }
        long refreshWall = System.nanoTime() - tStart;
        System.out.println("refresh_avg_ns=" + String.format(Locale.ROOT, "%.1f", refreshTotal / (double) refreshIters)
            + " (" + String.format(Locale.ROOT, "%.3f", refreshTotal / (double) refreshIters / 1000.0) + " us) wall_avg_us="
            + String.format(Locale.ROOT, "%.3f", refreshWall / (double) refreshIters / 1000.0));

        // Cached path repeated (per client sample within 1s)
        int cachedIters = 200000;
        cachedAt.setLong(plugin, 0L);
        lastNs.setLong(plugin, 0L);
        TargetLensPlugin.Snapshot warm = new TargetLensPlugin.Snapshot();
        captureSkills.invoke(plugin, warm, player);
        lastNs.setLong(plugin, System.nanoTime() + 60_000_000_000L);
        long cachedTotal = 0L;
        long cStart = System.nanoTime();
        for (int i = 0; i < cachedIters; i++) {
            TargetLensPlugin.Snapshot snap = new TargetLensPlugin.Snapshot();
            long a = System.nanoTime();
            captureSkills.invoke(plugin, snap, player);
            cachedTotal += System.nanoTime() - a;
        }
        long cachedWall = System.nanoTime() - cStart;
        System.out.println("cached_avg_ns=" + String.format(Locale.ROOT, "%.1f", cachedTotal / (double) cachedIters)
            + " (" + String.format(Locale.ROOT, "%.3f", cachedTotal / (double) cachedIters / 1000.0) + " us) wall_avg_us="
            + String.format(Locale.ROOT, "%.3f", cachedWall / (double) cachedIters / 1000.0));

        // JSON serialization with/without skills
        TargetLensPlugin.Snapshot jsonSnap = new TargetLensPlugin.Snapshot();
        jsonSnap.ts = 1798097573693L;
        jsonSnap.gameState = "LOGGED_IN";
        jsonSnap.canvasW = 765;
        jsonSnap.canvasH = 503;
        cachedAt.setLong(plugin, 0L);
        lastNs.setLong(plugin, 0L);
        captureSkills.invoke(plugin, jsonSnap, player);
        jsonSnap.hasSkills = true;
        String withSkills = (String) buildJson.invoke(plugin, jsonSnap);
        jsonSnap.hasSkills = false;
        String withoutSkills = (String) buildJson.invoke(plugin, jsonSnap);
        int jsonIters = 20000;
        jsonSnap.hasSkills = true;
        for (int i = 0; i < 1000; i++) buildJson.invoke(plugin, jsonSnap);
        long j0 = System.nanoTime();
        for (int i = 0; i < jsonIters; i++) buildJson.invoke(plugin, jsonSnap);
        long withNs = System.nanoTime() - j0;
        jsonSnap.hasSkills = false;
        for (int i = 0; i < 1000; i++) buildJson.invoke(plugin, jsonSnap);
        long j1 = System.nanoTime();
        for (int i = 0; i < jsonIters; i++) buildJson.invoke(plugin, jsonSnap);
        long withoutNs = System.nanoTime() - j1;
        System.out.println("json_bytes_with=" + withSkills.length() + " json_bytes_without=" + withoutSkills.length()
            + " json_bytes_delta=" + (withSkills.length() - withoutSkills.length()));
        System.out.println("json_with_avg_us=" + String.format(Locale.ROOT, "%.3f", withNs / (double) jsonIters / 1000.0)
            + " json_without_avg_us=" + String.format(Locale.ROOT, "%.3f", withoutNs / (double) jsonIters / 1000.0)
            + " json_delta_avg_us=" + String.format(Locale.ROOT, "%.3f", (withNs - withoutNs) / (double) jsonIters / 1000.0));
    }
}

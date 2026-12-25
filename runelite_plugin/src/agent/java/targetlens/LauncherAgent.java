package targetlens;

import java.io.File;
import java.lang.instrument.Instrumentation;
import java.util.Locale;
import java.util.jar.JarFile;

/**
 * Tiny Java agent referenced from RuneLite's launcher settings.json.
 *
 * <p>RuneLite only loads side-loaded plugins in developer mode, and the
 * official launcher always passes a launcher-version system property that
 * disables developer mode.  This agent runs before
 * {@code net.runelite.client.RuneLite.main}, clears that property (the
 * launcher settings also pass {@code --developer-mode} and {@code -ea}) and
 * appends the extra runtime jars (the full RuneLite API jar with gameval
 * classes and the Jagex auth helper) to the class path.  That lets RuneLite
 * started normally or via the Jagex Launcher load the Target Lens plugin.
 *
 * <p>It does not modify the game, plugins or input in any way.
 */
public final class LauncherAgent
{
	private LauncherAgent()
	{
	}

	public static void premain(String agentArgs, Instrumentation instrumentation)
	{
		System.clearProperty("runelite.launcher.version");

		String home = System.getProperty("user.home", "");
		if (home.isEmpty())
		{
			return;
		}
		File libs = new File(new File(home, ".runelite"), "target-lens-libs");
		File[] files = libs.listFiles();
		if (files == null)
		{
			return;
		}
		for (File file : files)
		{
			if (file == null || !file.isFile())
			{
				continue;
			}
			String name = file.getName().toLowerCase(Locale.ROOT);
			if (!name.endsWith(".jar"))
			{
				continue;
			}
			// Append only the jars that do not shadow classes in the runtime
			// API jar: the "extra" API jar contains only classes missing from
			// runelite-api-*-runtime.jar (gameval IDs etc.), and the Jagex auth
			// jar only contains the auth helper binary/resource.
			if (!name.startsWith("runelite-api-extra-")
				&& !name.startsWith("jagexauth-"))
			{
				continue;
			}
			try
			{
				instrumentation.appendToBootstrapClassLoaderSearch(new JarFile(file));
			}
			catch (Throwable ignored)
			{
				// Best effort: an unreadable optional jar must not block startup.
			}
		}
	}
}

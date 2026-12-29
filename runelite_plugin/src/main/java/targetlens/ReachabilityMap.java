package targetlens;

import net.runelite.api.CollisionData;
import net.runelite.api.WorldView;
import net.runelite.api.coords.LocalPoint;

/**
 * Flood-fill reachable tiles from the player on the current plane.
 *
 * Uses the same collision-flag masks as RuneLite's WorldArea movement check:
 * every visited tile must be free of BLOCK_MOVEMENT_FULL bits on the side it
 * is entered from, and diagonal moves additionally require both orthogonal
 * neighbour tiles to be passable.  When the collision map is missing the map
 * reports everything as reachable (never blocks targets because of missing
 * data).
 */
final class ReachabilityMap
{
	// Values from net.runelite.api.CollisionDataFlag (kept as literals so the
	// plugin also compiles against the stripped runtime API jar, which omits
	// that constants-only class).
	private static final int NORTH_WEST = 1;
	private static final int NORTH = 2;
	private static final int NORTH_EAST = 4;
	private static final int EAST = 8;
	private static final int SOUTH_EAST = 16;
	private static final int SOUTH = 32;
	private static final int SOUTH_WEST = 64;
	private static final int WEST = 128;
	private static final int FLOOR_DECORATION = 262144;
	private static final int FLOOR = 2097152;
	private static final int OBJECT = 256;
	private static final int FULL = OBJECT | FLOOR_DECORATION | FLOOR;

	private static final int[] DX = {1, -1, 0, 0, 1, 1, -1, -1};
	private static final int[] DY = {0, 0, 1, -1, 1, -1, 1, -1};

	private final WorldView worldView;
	private final int sizeX;
	private final int sizeY;
	private final boolean[] reachable;
	private final boolean available;
	private final int baseX;
	private final int baseY;
	private final String encoded;

	private ReachabilityMap(
		WorldView worldView, int sizeX, int sizeY, boolean[] reachable, boolean available,
		int baseX, int baseY)
	{
		this.worldView = worldView;
		this.sizeX = sizeX;
		this.sizeY = sizeY;
		this.reachable = reachable;
		this.available = available;
		this.baseX = baseX;
		this.baseY = baseY;
		this.encoded = available && reachable != null && sizeX > 0 && sizeY > 0
			? encode(reachable, sizeX, sizeY) : null;
	}

	/**
	 * Compact bitmask of the flood-filled reachable grid, row-major by world
	 * tile y then x (bit index = y * sizeX + x), base64 encoded.  Cached once
	 * per rebuild so snapshots stay cheap on the client thread.
	 */
	private static String encode(boolean[] grid, int sx, int sy)
	{
		int total = sx * sy;
		byte[] bytes = new byte[(total + 7) / 8];
		for (int y = 0; y < sy; y++)
		{
			int row = y * sx;
			for (int x = 0; x < sx; x++)
			{
				if (grid[x * sy + y])
				{
					int bit = row + x;
					bytes[bit >> 3] |= (byte) (1 << (bit & 7));
				}
			}
		}
		return java.util.Base64.getEncoder().encodeToString(bytes);
	}

	static ReachabilityMap unavailable(WorldView worldView)
	{
		return new ReachabilityMap(worldView, 0, 0, null, false, 0, 0);
	}

	static ReachabilityMap build(
		WorldView worldView, int startSceneX, int startSceneY, int plane)
	{
		if (worldView == null)
		{
			return unavailable(null);
		}
		CollisionData[] maps = worldView.getCollisionMaps();
		if (maps == null || plane < 0 || plane >= maps.length || maps[plane] == null)
		{
			return unavailable(worldView);
		}
		int[][] flags = maps[plane].getFlags();
		if (flags == null || flags.length == 0 || flags[0] == null)
		{
			return unavailable(worldView);
		}
		int sx = flags.length;
		int sy = flags[0].length;
		if (sy == 0 || startSceneX < 0 || startSceneY < 0
			|| startSceneX >= sx || startSceneY >= sy)
		{
			return unavailable(worldView);
		}
		return new ReachabilityMap(
			worldView, sx, sy, flood(flags, startSceneX, startSceneY), true,
			worldView.getBaseX(), worldView.getBaseY());
	}

	boolean hasGrid()
	{
		return available && encoded != null;
	}

	int gridBaseX()
	{
		return baseX;
	}

	int gridBaseY()
	{
		return baseY;
	}

	int gridWidth()
	{
		return sizeX;
	}

	int gridHeight()
	{
		return sizeY;
	}

	String gridEncoded()
	{
		return encoded;
	}

	/** Flood-fill reachable tiles on a collision grid (row = scene x, col = scene y). */
	static boolean[] flood(int[][] flags, int startSceneX, int startSceneY)
	{
		int sx = flags.length;
		int sy = flags[0].length;
		boolean[] visited = new boolean[sx * sy];
		int[] queue = new int[sx * sy];
		int head = 0;
		int tail = 0;
		int start = startSceneX * sy + startSceneY;
		visited[start] = true;
		queue[tail++] = start;
		while (head < tail)
		{
			int index = queue[head++];
			int x = index / sy;
			int y = index - x * sy;
			for (int dir = 0; dir < DX.length; dir++)
			{
				int dx = DX[dir];
				int dy = DY[dir];
				int nx = x + dx;
				int ny = y + dy;
				if (nx < 0 || ny < 0 || nx >= sx || ny >= sy || flags[nx] == null)
				{
					continue;
				}
				int next = nx * sy + ny;
				if (visited[next] || !canStep(flags, x, y, dx, dy))
				{
					continue;
				}
				visited[next] = true;
				queue[tail++] = next;
			}
		}
		return visited;
	}

	static boolean canStep(int[][] flags, int x, int y, int dx, int dy)
	{
		int nx = x + dx;
		int ny = y + dy;
		if (nx < 0 || ny < 0 || nx >= flags.length || flags[nx] == null
			|| ny >= flags[nx].length)
		{
			return false;
		}
		int target = flags[nx][ny];
		if ((target & FULL) != 0)
		{
			return false;
		}
		if (dx > 0 && (target & WEST) != 0)
		{
			return false;
		}
		if (dx < 0 && (target & EAST) != 0)
		{
			return false;
		}
		if (dy > 0 && (target & SOUTH) != 0)
		{
			return false;
		}
		if (dy < 0 && (target & NORTH) != 0)
		{
			return false;
		}
		if (dx != 0 && dy != 0)
		{
			int diag;
			if (dx < 0 && dy < 0)
			{
				diag = NORTH_EAST;
			}
			else if (dx < 0)
			{
				diag = SOUTH_EAST;
			}
			else if (dy < 0)
			{
				diag = NORTH_WEST;
			}
			else
			{
				diag = SOUTH_WEST;
			}
			if ((target & diag) != 0)
			{
				return false;
			}
			int maskH = FULL | (dx < 0
				? EAST
				: WEST);
			int maskV = FULL | (dy < 0
				? NORTH
				: SOUTH);
			if ((flags[nx][y] & maskH) != 0)
			{
				return false;
			}
			if ((flags[x][ny] & maskV) != 0)
			{
				return false;
			}
		}
		return true;
	}

	private boolean sceneReachable(int sceneX, int sceneY)
	{
		if (sceneX < 0 || sceneY < 0 || sceneX >= sizeX || sceneY >= sizeY)
		{
			return false;
		}
		return reachable[sceneX * sizeY + sceneY];
	}

	boolean sceneTileReachable(int sceneX, int sceneY)
	{
		if (!available)
		{
			return true;
		}
		return sceneReachable(sceneX, sceneY);
	}

	boolean tileReachable(int worldX, int worldY)
	{
		if (!available)
		{
			return true;
		}
		LocalPoint local = LocalPoint.fromWorld(worldView, worldX, worldY);
		if (local == null)
		{
			return false;
		}
		return sceneReachable(local.getSceneX(), local.getSceneY());
	}

	/** True when any tile of the NPC's footprint is reachable. */
	boolean footprintReachable(int worldX, int worldY, int width, int height)
	{
		if (!available)
		{
			return true;
		}
		LocalPoint local = LocalPoint.fromWorld(worldView, worldX, worldY);
		if (local == null)
		{
			return false;
		}
		int sx = local.getSceneX();
		int sy = local.getSceneY();
		int w = Math.max(1, width);
		int h = Math.max(1, height);
		for (int dx = 0; dx < w; dx++)
		{
			for (int dy = 0; dy < h; dy++)
			{
				if (sceneReachable(sx + dx, sy + dy))
				{
					return true;
				}
			}
		}
		return false;
	}

	/** True when any tile within ``radius`` of the tile is reachable. */
	boolean nearbyReachable(int worldX, int worldY, int radius)
	{
		if (!available)
		{
			return true;
		}
		LocalPoint local = LocalPoint.fromWorld(worldView, worldX, worldY);
		if (local == null)
		{
			return false;
		}
		int sx = local.getSceneX();
		int sy = local.getSceneY();
		int r = Math.max(0, radius);
		for (int dx = -r; dx <= r; dx++)
		{
			for (int dy = -r; dy <= r; dy++)
			{
				if (sceneReachable(sx + dx, sy + dy))
				{
					return true;
				}
			}
		}
		return false;
	}

	/** True when any tile on or within one tile of the object footprint is reachable. */
	boolean objectReachable(int worldX, int worldY, int width, int height)
	{
		if (!available)
		{
			return true;
		}
		LocalPoint local = LocalPoint.fromWorld(worldView, worldX, worldY);
		if (local == null)
		{
			return false;
		}
		int sx = local.getSceneX();
		int sy = local.getSceneY();
		int w = Math.max(1, width);
		int h = Math.max(1, height);
		for (int dx = -1; dx <= w; dx++)
		{
			for (int dy = -1; dy <= h; dy++)
			{
				if (sceneReachable(sx + dx, sy + dy))
				{
					return true;
				}
			}
		}
		return false;
	}
}

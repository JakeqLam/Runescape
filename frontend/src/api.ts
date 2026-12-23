export type Bounds = { left: number; top: number; width: number; height: number };
export type DesktopWindow = {
  id: string; pid: number; title: string; minimized: boolean; bounds: Bounds | null;
};
export type Frame = {
  image: string; width: number; height: number; elapsed_ms: number;
  bounds?: Bounds; mode?: "source" | "edges";
};
export type Health = { status: string; version: string; platform: string; desktop_capture: boolean; opencv: string };

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch("/api" + path, { ...init, cache: "no-store" });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `API error ${response.status}`);
  }
  return response.json() as Promise<T>;
}

import { readFile } from "node:fs/promises";
import path from "node:path";

// Kehitys: kuvat paikallisesta out/sivu-hakemistosta. Tuotannossa kuvat haetaan suoraan DATA_URL:sta (Blob).
export async function GET(_req: Request, ctx: RouteContext<"/data/[...path]">) {
  if (process.env.DATA_URL) return new Response("Not found", { status: 404 });
  const { path: parts } = await ctx.params;
  if (parts.some((p) => !/^[A-Za-z0-9_.-]+$/.test(p) || p.startsWith("."))) return new Response("Bad request", { status: 400 });
  const dir = process.env.DATA_DIR ?? path.resolve(/*turbopackIgnore: true*/ process.cwd(), "..", "out", "sivu");
  try {
    const body = await readFile(path.join(/*turbopackIgnore: true*/ dir, ...parts));
    const type = parts.at(-1)!.endsWith(".jpg") ? "image/jpeg" : "application/json";
    return new Response(body, { headers: { "Content-Type": type } });
  } catch {
    return new Response("Not found", { status: 404 });
  }
}

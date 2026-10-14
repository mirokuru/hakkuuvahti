import { revalidateTag } from "next/cache";
import { DATA_TAG } from "@/lib/tag";

// Viikkoajo kutsuu tätä aineiston julkaisun jälkeen: Authorization: Bearer $REVALIDATE_SECRET
export async function POST(req: Request) {
  const secret = process.env.REVALIDATE_SECRET;
  if (!secret || req.headers.get("authorization") !== `Bearer ${secret}`) {
    return Response.json({ ok: false }, { status: 401 });
  }
  revalidateTag(DATA_TAG, "max");
  return Response.json({ ok: true, now: Date.now() });
}

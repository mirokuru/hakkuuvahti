"use client";
import Link from "next/link";
import { authClient, kirjaudu } from "@/lib/auth-client";

/** Sivun yläreunan kirjautumispalkki. Lukeminen ei vaadi kirjautumista. */
export function Kirjautuminen() {
  const { data, isPending } = authClient.useSession();
  if (isPending) return <div className="userbar" aria-hidden="true" />;
  const u = data?.user as { name: string; rooli?: string } | undefined;
  return (
    <div className="userbar">
      {u ? (
        <>
          <span>{u.name}</span>
          {u.rooli === "yllapitaja" && <Link href="/yllapito">Ylläpito</Link>}
          <button type="button" className="linkbtn" onClick={() => authClient.signOut()}>Kirjaudu ulos</button>
        </>
      ) : (
        <button type="button" className="linkbtn" onClick={kirjaudu}>Kirjaudu Google-tilillä</button>
      )}
    </div>
  );
}

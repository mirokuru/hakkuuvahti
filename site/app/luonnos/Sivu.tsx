import Link from "next/link";
import { Luonnos } from "@/components/Luonnos";
import { getAlerts, getKattavuus, getKohteet } from "@/lib/data";
import { fmtD, toCard } from "@/lib/fmt";
import { getTilat } from "@/lib/tilat";

// Käyttöliittymäluonnoksen yhteinen runko: A = hälytyksittäin (/luonnos), B = kohteittain (/luonnos/kohteet)
export async function LuonnosSivu({ mode }: { mode: "halytykset" | "kohteet" }) {
  const [alerts, kohteet, kattavuus, tilat] = await Promise.all([getAlerts(), getKohteet(), getKattavuus(), getTilat()]);
  const latest = alerts.map((a) => a.viety).filter(Boolean).sort().pop();
  return (
    <div className="wrap">
      <div className="lz-draft">
        <b>Luonnos</b>
        <nav aria-label="Luonnoksen vaihtoehdot">
          <Link href="/luonnos" aria-current={mode === "halytykset" ? "page" : undefined}>A · Hälytyksittäin</Link>
          <Link href="/luonnos/kohteet" aria-current={mode === "kohteet" ? "page" : undefined}>B · Kohteittain</Link>
          <Link href="/">Nykyinen sivu</Link>
        </nav>
      </div>
      <header className="top lz-top">
        <div>
          <div className="eyebrow">Hakkuuvahti · datakeskushankkeet<Link className="pilot" href="/#tietoa">Kokeiluversio</Link></div>
          <h1>Hakkuuvahdin hälytykset</h1>
          <p>Vihjeitä metsän raivauksesta ja rakentamisaikeista datakeskushankkeiden alueilla. Laillisuuden arvioi viranomainen.</p>
        </div>
        <div className="updated">{latest ? `Päivitetty ${fmtD(latest)}` : ""}</div>
      </header>
      <Luonnos mode={mode} alerts={alerts.map(toCard)} kohteet={kohteet} kattavuus={kattavuus} tilat={tilat} />
    </div>
  );
}

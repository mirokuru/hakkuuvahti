import { Etusivu } from "@/components/Etusivu";
import { Guide } from "@/components/Guide";
import { getAlerts, getKattavuus, getKohteet } from "@/lib/data";
import { fmtD, toCard } from "@/lib/fmt";
import { getTilat } from "@/lib/tilat";

export default async function Home() {
  const [alerts, kohteet, kattavuus, tilat] = await Promise.all([getAlerts(), getKohteet(), getKattavuus(), getTilat()]);
  const latest = alerts.map((a) => a.viety).filter(Boolean).sort().pop();
  return (
    <div className="wrap">
      <header className="top lz-top">
        <div>
          <div className="eyebrow">Hakkuuvahti · datakeskushankkeet<a className="pilot" href="#tietoa">Kokeiluversio</a></div>
          <h1>Hakkuuvahdin hälytykset</h1>
          <p>Vihjeitä metsän raivauksesta ja rakentamisaikeista datakeskushankkeiden alueilla. Jokainen hälytys on syy selvittää asiaa lisää. Laillisuuden arvioi viranomainen.</p>
        </div>
        <div className="updated">{latest ? `Päivitetty ${fmtD(latest)}` : ""}</div>
      </header>
      <Etusivu alerts={alerts.map(toCard)} kohteet={kohteet} kattavuus={kattavuus} tilat={tilat} />
      <Guide />
    </div>
  );
}

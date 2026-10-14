import { AlertList } from "@/components/AlertList";
import { Guide } from "@/components/Guide";
import { getAlerts, getKattavuus, getKohteet } from "@/lib/data";
import { fmtD, toCard } from "@/lib/fmt";

export default async function Home() {
  const [alerts, kohteet, kattavuus] = await Promise.all([getAlerts(), getKohteet(), getKattavuus()]);
  const latest = alerts.map((a) => a.viety).filter(Boolean).sort().pop();
  return (
    <div className="wrap">
      <header className="top">
        <div>
          <div className="eyebrow">Hakkuuvahti · datakeskushankkeet<a className="pilot" href="#tietoa">Kokeiluversio</a></div>
          <h1>Hakkuuvahdin hälytykset</h1>
          <p>Vihjeitä metsän raivauksesta ja rakentamisaikeista datakeskushankkeiden alueilla. Jokainen hälytys on syy selvittää asiaa lisää. Laillisuuden arvioi viranomainen.</p>
        </div>
        <div className="updated">{latest ? `Päivitetty ${fmtD(latest)}` : ""}</div>
      </header>
      <AlertList alerts={alerts.map(toCard)} kohteet={kohteet} kattavuus={kattavuus} />
      <Guide />
    </div>
  );
}

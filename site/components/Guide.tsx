import { Palaute } from "./Palaute";

// Tietoa palvelusta ja lukuohje (siirretty hälytyslistasivulta)
export function Guide() {
  return (
    <>
      <section className="guide about" id="tietoa">
        <div>
          <div className="eyebrow">Tietoa palvelusta</div>
          <h2>Kokeiluversio: vihjeitä, ei todisteita</h2>
        </div>
        <div className="guide-grid">
          <div><h3>Mikä tämä on</h3><p>Hakkuuvahti etsii avoimista aineistoista merkkejä metsän raivauksesta ja rakentamisaikeista datakeskushankkeiden alueilla. Se yhdistää Metsäkeskuksen metsänkäyttöilmoitukset, Ryhdin rakentamisluvat, datakeskusrekisterin hankkeet ja Sentinel-satelliittikuvat. Tarkoitus on auttaa järjestöjä, toimittajia ja aktiiveja löytämään tilanteita, joita kannattaa selvittää tarkemmin.</p></div>
          <div><h3>Mitä se ei ole</h3><p>Hälytys ei ole väite lainvastaisuudesta. Laillisuuden arvioi viranomainen. Satelliittitulkinnassa pikseli on 10 metriä, joten pinta-alat ovat arvioita. Koneita, maansiirtoja tai pieniä muutoksia ei näe. Avoin aineisto ei kerro, kuka metsänkäyttöilmoituksen on tehnyt. Palvelu ei hae eikä näytä kiinteistö- tai omistajatietoja.</p></div>
          <div><h3>Kattavuus ja päivitys</h3><p>Alueita analysoidaan vähitellen; sivun yläosan yhteenveto kertoo, montako hankealuetta on käyty läpi. Alue, jolla ei ole hälytyksiä, voi olla vielä analysoimatta. Päivityspäivä näkyy sivun yläkulmassa ja kunkin kohteen kohdalla. Datakeskusrekisterin hankkeista osalla ei ole sijaintia, eikä niitä ole mukana.</p></div>
          <div><h3>Palaute ja korjaukset</h3><p>Jos hälytys on väärä, siitä puuttuu jotain tai tiedät alueesta lisää, kerro siitä hälytyskortin <i>Anna palautetta</i> -painikkeella. Palaute vaatii kirjautumisen Google-tilillä, ja se näkyy vain palvelun ylläpitäjille. Älä kirjoita siihen muiden henkilötietoja tai luottamuksellisia lähteitä. Käsittelytilan merkitsevät ylläpitäjät ja kutsutut muokkaajat, ja se näkyy kaikille.</p>
            <div><Palaute label="Anna palautetta palvelusta" /></div></div>
        </div>
      </section>

      <section className="guide" id="ohje">
        <div>
          <div className="eyebrow">Ohje</div>
          <h2>Miten luet hälytyksen</h2>
        </div>
        <div className="levels">
          <table>
            <thead><tr><th>Taso</th><th>Mitä se tarkoittaa</th><th>Mistä tieto tulee</th></tr></thead>
            <tbody>
              <tr><td><b>1 · Paperisignaali</b></td><td>Hankkeen tarkastelualueelle on tehty metsänkäyttöilmoitus, jonka tarkoitus on maankäyttömuodon muutos, tai poikkeuksellisen suuri hakkuuilmoitus. Ilmoitus on aikomus, ei toteutunut hakkuu.</td><td>Suomen metsäkeskus</td></tr>
              <tr><td><b>1 · Lupasignaali</b></td><td>Alueelle on kirjattu rakentamislupia (toimisto-, tuotanto- tai muut rakennukset, maisemaa muuttavat toimenpiteet). Lupa kertoo rakentamisaikeesta, ei siitä, onko työ alkanut.</td><td>Ryhti (Syke)</td></tr>
              <tr><td><b>2 · Ensimmäiset merkit</b></td><td>Satelliittikuvissa näkyy hankkeen vyöhykkeellä alkava metsänpeitteen muutos, vähintään 5 ha. Tunnistus on herkkä, joten kyse voi olla myös tavallisesta metsänhoidosta.</td><td>Sentinel-2 ja Sentinel-1</td></tr>
              <tr><td><b>4 · YVA-kynnys</b></td><td>Ilmoitettu tai havaittu maankäyttömuodon muutos lähestyy tai ylittää 200 ha:n kynnyksen, jonka ylittyessä YVA-lain mukaan arvioidaan ympäristövaikutukset.</td><td>Metsäkeskus ja satelliitit</td></tr>
              <tr><td><b>B · Pysyvä muutos</b></td><td>Raivattu alue on yhä paljasta maata tai ei viherry seuraavana kesänä kuten tavallinen avohakkuu.</td><td>Sentinel-2, kesän kuvat</td></tr>
            </tbody>
          </table>
        </div>
        <div className="guide-grid">
          <div><h3>Korkea ja seuranta</h3><p>Seurantaan jäävät vihjeet, jotka selittyvät aiemmalla tavallisella hakkuuilmoituksella tai jotka osuvat jo valmiiksi avoimelle maalle. Niitä ei poisteta: jos hankealue jää pysyvästi puuttomaksi, kyse on maankäyttömuodon muutoksesta, ja vihje nousee korkeaksi.</p></div>
          <div><h3>Pinta-alan vaihteluväli</h3><p>Havaittu pinta-ala näytetään välinä. Alaraja sisältää vain ilmoitusalueiden pikselit, jotka ovat puuttomia uusimmassa selkeässä kuvassa. Yläraja sisältää myös 400 metrin vyöhykkeen ympärillä. &quot;Ylittää 200 ha&quot; sanotaan vain, kun alarajakin ylittää kynnyksen.</p></div>
          <div><h3>Yhtenäisyys</h3><p>YVA-kynnys koskee yhtenäiseksi katsottavaa aluetta. Työkalu ryhmittelee alle 400 metrin päässä toisistaan olevat kuviot. Lopullisen tulkinnan tekee viranomainen.</p></div>
          <div><h3>Mitä seuraavaksi</h3><p>Jokaisessa hälytyksessä on ehdotettu jatkotoimi. Lupapäätökset ja metsänkäyttöilmoitukset ovat julkisia, ja niitä voi pyytää kunnalta tai Metsäkeskukselta. Kohdenäkymän viestipohjilla voi pyytää asiakirjoja tai viranomaisen arvion.</p></div>
        </div>
        <p className="sources">Lähteet: Suomen metsäkeskus, metsänkäyttöilmoitukset ja metsämaski (CC BY 4.0) · Syke, Ryhti-tietojärjestelmän rakentamisluvat (CC BY 4.0) · sisältää muokattua Copernicus Sentinel-2- ja Sentinel-1-dataa · Maanmittauslaitos (CC BY 4.0) · Datakeskushankkeiden kansallinen rekisteri (CC BY 4.0) · Suomen ääriviiva: Natural Earth. Työkalu ei hae eikä näytä kiinteistö- tai omistajatietoja.</p>
      </section>
    </>
  );
}

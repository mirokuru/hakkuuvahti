#!/bin/bash
# Viikkoajo: `hakkuuvahti paivitys --julkaise` kaikille alueille. Windowsin Tehtävien ajoitus käynnistää tämän
# viikoittain ja kirjautumisen yhteydessä (scripts/ajastus.ps1); läppäri ei ole aina päällä, joten
# ajo kurotaan kiinni seuraavalla käynnistyskerralla.
#  - ohitetaan, jos edellinen onnistunut ajo on alle VALI_PAIVAA vanha (--pakota ohittaa tarkistuksen)
#  - ohitetaan, jos edellinen ajo on yhä käynnissä (flock)
#  - loki: out/paivitys/loki/<aika>.log, onnistumisen merkki: out/paivitys/viimeisin_ok
set -u
cd "$(dirname "$0")/.."
VALI_PAIVAA=${VALI_PAIVAA:-6}
D=out/paivitys
mkdir -p $D/loki
exec 9>$D/viikkoajo.lock
if ! flock -n 9; then
  echo "$(date '+%F %T') ohitettu: edellinen ajo käynnissä" >> $D/viikkoajo.log
  exit 0
fi
if [ "${1:-}" != "--pakota" ] && [ -f $D/viimeisin_ok ] \
   && [ -n "$(find $D/viimeisin_ok -mtime -$VALI_PAIVAA)" ]; then
  echo "$(date '+%F %T') ohitettu: edellinen onnistunut ajo $(date -r $D/viimeisin_ok '+%F %T')" >> $D/viikkoajo.log
  exit 0
fi
LOG=$D/loki/$(date +%F_%H%M).log
echo "$(date '+%F %T') alkaa, loki $LOG" >> $D/viikkoajo.log
start=$(date +%s)
.venv/bin/hakkuuvahti paivitys --julkaise > "$LOG" 2>&1
rc=$?
min=$(( ($(date +%s) - start) / 60 ))
# Onnistunut = komento päättyi nollaan ja julkaisu meni läpi (ajon yhteenveto: "julkaistu": true)
viimeisin=$(ls -t $D/*.json 2>/dev/null | head -1)
if [ $rc -eq 0 ] && [ -n "$viimeisin" ] && grep -q '"julkaistu": true' "$viimeisin"; then
  touch $D/viimeisin_ok
  echo "$(date '+%F %T') valmis ($min min): $(grep -o 'päivitys valmis.*' "$LOG" | tail -1)" >> $D/viikkoajo.log
else
  echo "$(date '+%F %T') VIRHE ($min min, rc=$rc), ks. $LOG" >> $D/viikkoajo.log
  exit 1
fi

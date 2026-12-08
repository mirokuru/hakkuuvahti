# Rekisteröi Hakkuuvahdin viikkoajon Windowsin Tehtävien ajoitukseen (nykyinen käyttäjä, ei vaadi järjestelmänvalvojaa).
# Ajo: sunnuntaisin klo 3 sekä 15 min kirjautumisen tai lepotilasta heräämisen jälkeen; scripts/viikkoajo.sh ohittaa ajon, jos edellinen onnistunut
# on alle 6 päivää vanha. Jos kone on ajoitettuna aikana kiinni, ajo käynnistyy heti kun kone on taas päällä.
# Poisto: Unregister-ScheduledTask -TaskName Hakkuuvahti-viikkoajo
$name = "Hakkuuvahti-viikkoajo"
$distro = "Ubuntu"
$user = "miro"
$script = "/home/miro/code/ymparistovahti/scripts/viikkoajo.sh"

# conhost --headless: ei konsoli-ikkunaa ajon ajaksi
$action = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\conhost.exe" `
    -Argument "--headless $env:WINDIR\System32\wsl.exe -d $distro -u $user -- bash $script"
$weekly = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 3am
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$logon.Delay = "PT15M"
# Herääminen lepotilasta (System-loki, Power-Troubleshooter id 1): läppäri yleensä nukkuu eikä käynnisty uudelleen,
# joten kirjautumisliipaisin ei laukea (12/2026: 6.12. ajo jäi väliin). Ajo 15 min heräämisen jälkeen.
$wakeClass = Get-CimClass -Namespace Root/Microsoft/Windows/TaskScheduler -ClassName MSFT_TaskEventTrigger
$wake = New-CimInstance -CimClass $wakeClass -ClientOnly
$wake.Enabled = $true
$wake.Delay = "PT15M"
$wake.Subscription = '<QueryList><Query Id="0" Path="System"><Select Path="System">' +
    "*[System[Provider[@Name='Microsoft-Windows-Power-Troubleshooter'] and EventID=1]]" +
    '</Select></Query></QueryList>'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RunOnlyIfNetworkAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 12) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $name -Action $action -Trigger @($weekly, $logon, $wake) -Settings $settings `
    -Principal $principal -Description "Hakkuuvahti: hakkuuvahti paivitys --julkaise (scripts/viikkoajo.sh)" -Force |
    Select-Object TaskName, State

# Rekisteröi Hakkuuvahdin viikkoajon Windowsin Tehtävien ajoitukseen (nykyinen käyttäjä, ei vaadi järjestelmänvalvojaa).
# Ajo: sunnuntaisin klo 3 ja 15 min kirjautumisen jälkeen; scripts/viikkoajo.sh ohittaa ajon, jos edellinen onnistunut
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
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RunOnlyIfNetworkAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 12) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $name -Action $action -Trigger @($weekly, $logon) -Settings $settings `
    -Principal $principal -Description "Hakkuuvahti: hakkuuvahti paivitys --julkaise (scripts/viikkoajo.sh)" -Force |
    Select-Object TaskName, State

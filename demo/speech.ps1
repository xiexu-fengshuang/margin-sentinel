# Windows PowerShell 5.1. Local synthesis only.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice.SelectVoice('Microsoft Huihui Desktop')
    $voice.Rate = 1
    $dir = Join-Path $PSScriptRoot 'out/voice'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $cues = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'narration.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    for ($i=0; $i -lt $cues.Count; $i++) {
        $voice.SetOutputToWaveFile((Join-Path $dir "$i.wav"))
        $voice.Speak($cues[$i][1])
        $voice.SetOutputToNull()
    }
} finally {
    $voice.Dispose()
}

# APK Analysis

Notes from decompiling the Beeline Android app.

## Setup

1. Install jadx: `brew install jadx`
2. Download Beeline APK from APKMirror (search "Beeline - Smart Navigation" by Relish Technologies)
3. Place APK in `apk-analysis/apk/` (gitignored)
4. Decompile: `jadx -d apk-analysis/decompiled apk-analysis/apk/beeline.apk`

# Gap Investigation: Ride-Start Gate

Summary: The ride-start gate (`deviceDisplayCoordinator`) only flips to `true` during onboarding, so the main ride-start trigger path outside onboarding remains unresolved.

Findings
- The coordinator is a thin `MutableStateFlow<Boolean>` wrapper; all writes go through `d9/a.b(boolean)`. See `apk-analysis/decompiled/sources/d9/a.java:11-20`.
- The only writer found is in `NavigationOnboardingViewModel`, which maps the onboarding screen to `true` only when `NavigationOnboardingScreen.ORIENTATION_VELO` is current, then calls `deviceDisplayCoordinator.b(z10)`. See `apk-analysis/decompiled/sources/co/beeline/ui/onboarding/navigation/NavigationOnboardingViewModel.java:97-286`.
- Onboarding cleanup resets the gate to `false` (`onCleared()` and `stop()`), so nothing else reopens it. See `apk-analysis/decompiled/sources/co/beeline/ui/onboarding/navigation/NavigationOnboardingViewModel.java:756-784`.
- The ride orchestrator consumes the gate but does not write it. See `apk-analysis/decompiled/sources/e9/e.java:313-325`.
- Remaining references are DI wiring only (no writes): `apk-analysis/decompiled/sources/i8/h.java:722-738`, `apk-analysis/decompiled/sources/dd/c.java:51-95`, `apk-analysis/decompiled/sources/z8/d0.java`, `apk-analysis/decompiled/sources/co/beeline/a.java`.

Implications
- Unless a dynamic or remote-config path mutates the onboarding screen state, normal ride-start flows have no visible way to signal the display coordinator, so the gate could remain closed in non-onboarding contexts.

Update (2026-03-01)
- Checked for dynamic/reflective/remote-config writers and found none beyond onboarding; `deviceDisplayCoordinator.b(true)` appears exclusively tied to `NavigationOnboardingScreen.ORIENTATION_VELO` in `NavigationOnboardingViewModel`. Confidence: high (codebase search + no feature-flag/remote-config gating found).

Next Steps
- Confirm whether onboarding screen state is set or faked elsewhere (reflection, remote config, or side-effects) to open the gate.
- If not, identify or implement the intended non-onboarding writer for `deviceDisplayCoordinator.b(true)`.

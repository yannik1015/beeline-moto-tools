# LocationHelper → Navigation Hookup Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Wire the navigation snapshot pipeline to the LocationHelper subprocess that already runs for geomagnetics, so the nav session gets real GPS data automatically.

**Architecture:** Expose location data from the geomagnetics provider chain via `get_location()`, then adapt it into a `PositionSource` for the navigation session. Same single LocationHelper subprocess — no duplication. Manual position override still works via `FallbackPositionSource`.

**Tech Stack:** Python 3, Swift (LocationHelper), pytest

**Design doc:** `docs/plans/2026-03-01-navigation-snapshot-pipeline-design.md`

---

### Task 1: Extend LocationHelper.swift with speed and course

**Files:**
- Edit: `tools/location-helper/LocationHelper.swift`

CoreLocation's `CLLocation` provides `speed` (m/s, -1 when invalid) and `course` (degrees clockwise from north, -1 when invalid). Add both to the JSON output.

**Steps:**
1. In `locationManager(_:didUpdateLocations:)`, extend the emit dictionary:
   - Add `"speed_mps": loc.speed` when `loc.speed >= 0`
   - Add `"course_deg": loc.course` when `loc.course >= 0`
2. Rebuild: `./tools/build_location_helper.sh`

---

### Task 2: Add `get_location()` to geomagnetics providers

**Files:**
- Edit: `src/system/geomagnetics.py`

**Steps:**

1. In `HelperWMMGeomagneticsProvider`:
   - Add `_last_speed: float | None = None` and `_last_heading: float | None = None` fields
   - In `_read_loop`, parse `speed_mps` and `course_deg` from the JSON payload (treat missing or < 0 as None)
   - Store them under the existing `_lock` alongside `_last_location`
   - Add `get_location() -> tuple[float, float, float] | None` — returns `_last_location` under lock
   - Add `get_speed_heading() -> tuple[float | None, float | None]` — returns `(_last_speed, _last_heading)` under lock

2. In `MacOSWMMGeomagneticsProvider`:
   - Add `get_location() -> tuple[float, float, float] | None` — reads coord + altitude from `self._location`
   - Add `get_speed_heading() -> tuple[float | None, float | None]` — reads speed/course from `self._location` (>= 0 check)

3. In `FallbackGeomagneticsProvider`:
   - Add `get_location()` — delegates to `self._primary` if it has the method, else None
   - Add `get_speed_heading()` — same delegation pattern

---

### Task 3: Create `LocationProviderPositionSource` and `FallbackPositionSource`

**Files:**
- Edit: `src/navigation/sources.py`

**Steps:**

1. Add `LocationProviderPositionSource`:
   ```python
   class LocationProviderPositionSource:
       """Adapts a geomagnetics provider's location into a PositionSource."""

       def __init__(
           self,
           get_location: Callable[[], tuple[float, float, float] | None],
           get_speed_heading: Callable[[], tuple[float | None, float | None]] | None = None,
       ) -> None:
           ...

       def get_position(self) -> Position | None:
           loc = self._get_location()
           if loc is None:
               return None
           lat, lon, _alt = loc
           speed, heading = (None, None)
           if self._get_speed_heading:
               speed, heading = self._get_speed_heading()
           return Position(latitude=lat, longitude=lon, speed=speed, heading=heading)
   ```

2. Add `FallbackPositionSource`:
   ```python
   class FallbackPositionSource:
       """Prefers manual position, falls back to primary."""

       def __init__(self, manual: ManualPositionSource, primary: PositionSource) -> None:
           ...

       def get_position(self) -> Position | None:
           manual = self._manual.get_position()
           if manual is not None:
               return manual
           return self._primary.get_position()
   ```

---

### Task 4: Wire up in `app.py`

**Files:**
- Edit: `src/tui/app.py`

**Steps:**

1. Import `LocationProviderPositionSource`, `FallbackPositionSource`
2. After the geomagnetics provider is created (around line 236), build the position source chain:
   ```python
   self._manual_nav_position_source = ManualPositionSource()
   nav_primary = self._build_nav_position_source(self._geomagnetics_provider)
   self._nav_position_source = FallbackPositionSource(
       manual=self._manual_nav_position_source,
       primary=nav_primary,
   )
   ```
3. Add helper `_build_nav_position_source()` that checks if the provider has `get_location` and wraps it in `LocationProviderPositionSource`, falling back to a no-op source
4. Update `nav_position` command to write to `self._manual_nav_position_source` (instead of `self._nav_position_source`)

---

### Task 5: Tests

**Files:**
- Edit: `tests/test_navigation.py`

**Steps:**

1. Test `LocationProviderPositionSource`:
   - Returns None when location callable returns None
   - Converts (lat, lon, alt) → Position(lat, lon) with speed=None, heading=None
   - Passes through speed and heading when get_speed_heading provided

2. Test `FallbackPositionSource`:
   - Returns primary when no manual position set
   - Returns manual when set, ignoring primary
   - Returns None when both return None

---

### Task 6: Run tests and verify

Run `pytest` — all existing + new tests pass.

---

## Verification

1. `pytest` — all tests pass
2. Manual: launch TUI, check `geomagnetics_status` shows location data, set `nav_destination`, confirm nav session ticks with real GPS (visible in log output)

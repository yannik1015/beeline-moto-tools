"""Geomagnetics sample providers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import time
import json
import subprocess
import threading
from typing import Callable, Protocol


@dataclass(frozen=True)
class GeomagneticsSample:
    declination: float
    inclination: float
    field_strength: float


class GeomagneticsProvider(Protocol):
    name: str

    def get_sample(self) -> GeomagneticsSample | None:
        """Return the latest geomagnetics sample, or None if unavailable."""


class ManualGeomagneticsProvider:
    """In-memory provider for manual samples (e.g., CLI input)."""

    name = "manual"

    def __init__(self) -> None:
        self._sample: GeomagneticsSample | None = None

    def set_sample(self, sample: GeomagneticsSample) -> None:
        self._sample = sample

    def get_sample(self) -> GeomagneticsSample | None:
        return self._sample


def _decimal_year(ts: datetime) -> float:
    year = ts.year
    start = datetime(year, 1, 1)
    end = datetime(year + 1, 1, 1)
    year_seconds = (end - start).total_seconds()
    elapsed = (ts - start).total_seconds()
    return year + (elapsed / year_seconds)


def compute_wmm_sample(
    latitude: float,
    longitude: float,
    altitude_m: float = 0.0,
    when: datetime | None = None,
) -> GeomagneticsSample | None:
    """Compute geomagnetics sample from WMM model for a location."""
    try:
        from pywmm import WMMv2
    except Exception:
        return None
    ts = when or datetime.utcnow()
    year = _decimal_year(ts)
    alt_km = altitude_m / 1000.0
    wmm = WMMv2()
    return _wmm_sample_from_model(wmm, latitude, longitude, year, alt_km)


def _wmm_sample_from_model(
    wmm: object,
    latitude: float,
    longitude: float,
    year: float,
    altitude_km: float,
) -> GeomagneticsSample | None:
    if hasattr(wmm, "calculate_geomagnetic"):
        try:
            wmm.calculate_geomagnetic(latitude, longitude, year, altitude_km)
            return GeomagneticsSample(
                declination=float(wmm.dec),
                inclination=float(wmm.dip),
                field_strength=float(wmm.ti),
            )
        except Exception:
            return None
    try:
        decl = wmm.get_declination(latitude, longitude, year, altitude_km)
        dip = wmm.get_dip_angle(latitude, longitude, year, altitude_km)
        intensity = wmm.get_intensity(latitude, longitude, year, altitude_km)
    except Exception:
        return None
    return GeomagneticsSample(
        declination=float(decl),
        inclination=float(dip),
        field_strength=float(intensity),
    )


class FallbackGeomagneticsProvider:
    """Prefer a primary provider, with optional manual override."""

    def __init__(self, primary: GeomagneticsProvider, manual: ManualGeomagneticsProvider) -> None:
        self._primary = primary
        self._manual = manual
        self.name = f"{primary.name}+manual"

    def set_manual_sample(self, sample: GeomagneticsSample) -> None:
        self._manual.set_sample(sample)

    def get_sample(self) -> GeomagneticsSample | None:
        manual = self._manual.get_sample()
        if manual is not None:
            return manual
        return self._primary.get_sample()

    def get_location(self) -> tuple[float, float, float] | None:
        getter = getattr(self._primary, "get_location", None)
        if callable(getter):
            return getter()
        return None

    def get_speed_heading(self) -> tuple[float | None, float | None]:
        getter = getattr(self._primary, "get_speed_heading", None)
        if callable(getter):
            return getter()
        return None, None


def _default_helper_path() -> Path:
    repo_root = Path(__file__).resolve().parents[2]
    repo_path = repo_root / "tools" / "LocationHelper.app" / "Contents" / "MacOS" / "LocationHelper"
    if repo_path.exists():
        return repo_path
    return Path("/Applications/LocationHelper.app/Contents/MacOS/LocationHelper")


class HelperWMMGeomagneticsProvider:
    """Geomagnetics provider using a helper app + WMM."""

    name = "helper-wmm"

    def __init__(self, helper_path: Path | None = None, log: Callable[[str], None] | None = None) -> None:
        self._log = log
        self._helper_path = helper_path or _default_helper_path()
        if not self._helper_path.exists():
            raise RuntimeError(f"Helper not found: {self._helper_path}")
        self._lock = threading.Lock()
        self._last_location: tuple[float, float, float] | None = None
        self._last_speed: float | None = None
        self._last_heading: float | None = None
        self.last_location_time: float | None = None
        self._proc = subprocess.Popen(
            [str(self._helper_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()

    def _read_loop(self) -> None:
        if not self._proc.stdout:
            return
        for line in self._proc.stdout:
            line = line.strip()
            if not line:
                continue
            if not (line.startswith("{") and line.endswith("}")):
                continue
            try:
                payload = json.loads(line)
                if "error" in payload:
                    if self._log:
                        self._log(f"Helper location error: {payload.get('error')}")
                    continue
                lat = float(payload["lat"])
                lon = float(payload["lon"])
                alt = float(payload.get("alt_m", 0.0))
                speed = payload.get("speed_mps")
                heading = payload.get("course_deg")
                speed_val = None
                heading_val = None
                try:
                    speed_val = float(speed)
                    if speed_val < 0:
                        speed_val = None
                except Exception:
                    speed_val = None
                try:
                    heading_val = float(heading)
                    if heading_val < 0:
                        heading_val = None
                except Exception:
                    heading_val = None
                with self._lock:
                    self._last_location = (lat, lon, alt)
                    self._last_speed = speed_val
                    self._last_heading = heading_val
                    self.last_location_time = time.monotonic()
            except Exception:
                if self._log:
                    self._log("Helper location parse failed.")

    def get_sample(self) -> GeomagneticsSample | None:
        with self._lock:
            loc = self._last_location
        if not loc:
            return None
        lat, lon, alt = loc
        return compute_wmm_sample(lat, lon, alt)

    def get_location(self) -> tuple[float, float, float] | None:
        with self._lock:
            return self._last_location

    def get_speed_heading(self) -> tuple[float | None, float | None]:
        with self._lock:
            return self._last_speed, self._last_heading


class MacOSWMMGeomagneticsProvider:
    """Geomagnetics provider using CoreLocation + pywmm on macOS."""

    name = "macos-wmm"

    def __init__(self, log: Callable[[str], None] | None = None) -> None:
        import platform

        if platform.system().lower() != "darwin":
            raise RuntimeError("MacOSWMMGeomagneticsProvider requires macOS")

        from pywmm import WMMv2

        try:
            from Foundation import NSObject
            import CoreLocation
        except Exception as exc:
            raise RuntimeError("CoreLocation unavailable") from exc

        self._wmm = WMMv2()
        self._now = datetime.utcnow
        self._location = None
        self._CoreLocation = CoreLocation
        self._NSObject = NSObject
        self._log = log

        self._delegate = self._make_delegate()
        self._manager = CoreLocation.CLLocationManager.alloc().init()
        self._manager.setDelegate_(self._delegate)
        self._log_authorization()
        if self._manager.respondsToSelector_("requestWhenInUseAuthorization"):
            try:
                self._manager.requestWhenInUseAuthorization()
                self._log_status("Requested CoreLocation authorization.")
            except Exception:
                pass
        try:
            self._manager.setDesiredAccuracy_(CoreLocation.kCLLocationAccuracyKilometer)
        except Exception:
            pass
        self._manager.startUpdatingLocation()
        self._log_status("CoreLocation started.")

    def _make_delegate(self):
        NSObject = self._NSObject
        CoreLocation = self._CoreLocation
        provider = self
        class_name = f"_GeomagDelegate_{id(self)}"

        def locationManager_didUpdateLocations_(self, _manager, locations):
            try:
                if locations:
                    provider._location = locations[-1]
            except Exception:
                pass

        def locationManager_didFailWithError_(self, _manager, _error):
            provider._log_status("CoreLocation update failed.")

        def locationManager_didChangeAuthorizationStatus_(self, _manager, _status):
            provider._log_authorization()

        def locationManagerDidChangeAuthorization_(self, _manager):
            provider._log_authorization()

        Delegate = type(
            class_name,
            (NSObject,),
            {
                "locationManager_didUpdateLocations_": locationManager_didUpdateLocations_,
                "locationManager_didFailWithError_": locationManager_didFailWithError_,
                "locationManager_didChangeAuthorizationStatus_": (
                    locationManager_didChangeAuthorizationStatus_
                ),
                "locationManagerDidChangeAuthorization_": locationManagerDidChangeAuthorization_,
            },
        )

        return Delegate.alloc().init()

    def _log_status(self, msg: str) -> None:
        if self._log:
            self._log(msg)

    def _log_authorization(self) -> None:
        label = self.authorization_status_label()
        if label:
            self._log_status(f"CoreLocation authorization: {label}")

    def authorization_status_label(self) -> str | None:
        try:
            status = self._CoreLocation.CLLocationManager.authorizationStatus()
        except Exception:
            return None
        return {
            0: "not_determined",
            1: "restricted",
            2: "denied",
            3: "authorized_always",
            4: "authorized_when_in_use",
        }.get(int(status), f"unknown({status})")

    def get_sample(self) -> GeomagneticsSample | None:
        if self._location is None:
            return None
        try:
            coord = self._location.coordinate()
            lat = coord.latitude
            lon = coord.longitude
            alt_km = (self._location.altitude() or 0.0) / 1000.0
            year = _decimal_year(self._now())
            sample = _wmm_sample_from_model(self._wmm, lat, lon, year, alt_km)
            return sample
        except Exception:
            return None

    def get_location(self) -> tuple[float, float, float] | None:
        if self._location is None:
            return None
        try:
            coord = self._location.coordinate()
            lat = coord.latitude
            lon = coord.longitude
            alt = float(self._location.altitude() or 0.0)
            return lat, lon, alt
        except Exception:
            return None

    def get_speed_heading(self) -> tuple[float | None, float | None]:
        if self._location is None:
            return None, None
        try:
            speed = float(self._location.speed())
            heading = float(self._location.course())
            if speed < 0:
                speed = None
            if heading < 0:
                heading = None
            return speed, heading
        except Exception:
            return None, None


def build_default_geomagnetics_provider(
    manual: ManualGeomagneticsProvider,
    log: Callable[[str], None] | None = None,
) -> GeomagneticsProvider:
    """Return the best available provider for this platform."""
    try:
        primary = HelperWMMGeomagneticsProvider(log=log)
        return FallbackGeomagneticsProvider(primary, manual)
    except Exception:
        pass
    try:
        primary = MacOSWMMGeomagneticsProvider(log=log)
    except Exception:
        return manual
    return FallbackGeomagneticsProvider(primary, manual)

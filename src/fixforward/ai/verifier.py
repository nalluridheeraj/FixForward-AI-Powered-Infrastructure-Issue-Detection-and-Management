"""Image forensics, EXIF origin/GPS verification, geocoding, and anti-spoofing checks."""

from __future__ import annotations

import hashlib
import io
import logging
from dataclasses import dataclass
from typing import Any

import requests
from PIL import ExifTags, Image, ImageStat

from fixforward.ai.duplicate_detector import haversine_meters
from fixforward.models import AIAnalysis, GeoLocation, IssueReport, TrustVerdict, VerificationResult

logger = logging.getLogger(__name__)

_GPS_INFO_TAG = next((tag for tag, name in ExifTags.TAGS.items() if name == "GPSInfo"), 34853)
_TAG_NAME_TO_ID = {name: tag for tag, name in ExifTags.TAGS.items()}
_GPS_TAGS = ExifTags.GPSTAGS
_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"


class InvalidImageError(ValueError):
    """Raised when uploaded bytes are not a valid image file."""


@dataclass
class ImageForensics:
    sha256: str
    phash: str
    width: int
    height: int
    exif_lat: float | None
    exif_lon: float | None
    has_camera_exif: bool
    camera_summary: str
    is_uniform_blank: bool


@dataclass
class GeocodeLookup:
    found: bool | None  # True=verified, False=explicitly not found, None=lookup unavailable
    latitude: float | None = None
    longitude: float | None = None
    display_name: str = ""


def _rational_to_float(val: Any) -> float:
    if isinstance(val, tuple) and len(val) == 2 and val[1]:
        return float(val[0]) / float(val[1])
    return float(val)


def _dms_to_decimal(dms: Any, ref: str) -> float | None:
    try:
        deg = _rational_to_float(dms[0])
        minutes = _rational_to_float(dms[1])
        seconds = _rational_to_float(dms[2])
        decimal = deg + (minutes / 60.0) + (seconds / 3600.0)
        if str(ref).upper() in ("S", "W"):
            decimal = -abs(decimal)
        return round(decimal, 6)
    except Exception:
        return None


def extract_exif_gps(img: Image.Image) -> tuple[float | None, float | None]:
    """Extract decimal (latitude, longitude) from Pillow image EXIF GPS tags."""
    try:
        exif = img.getexif()
        if not exif:
            return None, None
        gps_ifd = exif.get_ifd(_GPS_INFO_TAG)
        if not gps_ifd:
            return None, None

        parsed: dict[str, Any] = {}
        for key, val in gps_ifd.items():
            name = _GPS_TAGS.get(key, str(key))
            parsed[name] = val

        lat = _dms_to_decimal(parsed.get("GPSLatitude"), parsed.get("GPSLatitudeRef", "N"))
        lon = _dms_to_decimal(parsed.get("GPSLongitude"), parsed.get("GPSLongitudeRef", "E"))
        if lat is None or lon is None:
            return None, None
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            return None, None
        return lat, lon
    except Exception:
        return None, None


def extract_camera_exif(img: Image.Image) -> tuple[bool, str]:
    """Check whether standard camera hardware/capture EXIF tags exist."""
    try:
        exif = img.getexif()
        if not exif:
            return False, ""
        make = str(exif.get(_TAG_NAME_TO_ID.get("Make", 271), "") or "").strip()
        model = str(exif.get(_TAG_NAME_TO_ID.get("Model", 272), "") or "").strip()
        dt_orig = str(exif.get(_TAG_NAME_TO_ID.get("DateTimeOriginal", 36867), "") or "").strip()
        if not dt_orig:
            exif_ifd = exif.get_ifd(34665)
            if exif_ifd:
                dt_orig = str(exif_ifd.get(36867, "") or "").strip()
        has_camera = bool(make or model or dt_orig)
        summary = " ".join(part for part in (make, model, dt_orig) if part)
        return has_camera, summary
    except Exception:
        return False, ""


def compute_average_phash(img: Image.Image) -> str:
    """Compute a 64-bit average perceptual hash (16 hex chars) for near-duplicate detection."""
    gray = img.convert("L").resize((8, 8), Image.Resampling.LANCZOS)
    data_fn = getattr(gray, "get_flattened_data", gray.getdata)
    pixels = list(data_fn())
    avg = sum(pixels) / len(pixels)
    bits = "".join("1" if p >= avg else "0" for p in pixels)
    return f"{int(bits, 2):016x}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    """Compute bit-level Hamming distance between two 64-bit hex perceptual hashes."""
    if not h1 or not h2 or len(h1) != len(h2):
        return 64
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def inspect_image(image_bytes: bytes) -> ImageForensics:
    """Decode image bytes, compute hashes, and extract camera + GPS EXIF metadata."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.load()
            width, height = img.size
            exif_lat, exif_lon = extract_exif_gps(img)
            has_camera_exif, camera_summary = extract_camera_exif(img)
            phash = compute_average_phash(img)
            stat = ImageStat.Stat(img.convert("RGB"))
            is_uniform = max(stat.stddev) < 1.5
    except Exception as exc:
        raise InvalidImageError(f"Uploaded file is not a valid image: {exc}") from exc

    sha256 = hashlib.sha256(image_bytes).hexdigest()
    return ImageForensics(
        sha256=sha256,
        phash=phash,
        width=width,
        height=height,
        exif_lat=exif_lat,
        exif_lon=exif_lon,
        has_camera_exif=has_camera_exif,
        camera_summary=camera_summary,
        is_uniform_blank=is_uniform,
    )


def geocode_location(address: str, city_zone: str = "") -> GeocodeLookup:
    """Verify entered address/city against OpenStreetMap Nominatim geocoder."""
    query = f"{address.strip()}, {city_zone.strip()}" if city_zone.strip() else address.strip()
    if len(query.strip(", ")) < 3:
        return GeocodeLookup(found=False)

    headers = {"User-Agent": "FixForward-Civic-Triage/0.1 (verification)"}
    try:
        resp = requests.get(
            _NOMINATIM_URL,
            params={"q": query, "format": "json", "limit": 1},
            headers=headers,
            timeout=5,
        )
        if resp.status_code != 200:
            return GeocodeLookup(found=None)
        results = resp.json()
        if results:
            top = results[0]
            return GeocodeLookup(
                found=True,
                latitude=round(float(top["lat"]), 6),
                longitude=round(float(top["lon"]), 6),
                display_name=str(top.get("display_name", "")),
            )

        if city_zone.strip():
            city_resp = requests.get(
                _NOMINATIM_URL,
                params={"q": city_zone.strip(), "format": "json", "limit": 1},
                headers=headers,
                timeout=5,
            )
            if city_resp.status_code != 200:
                return GeocodeLookup(found=None)
            city_results = city_resp.json()
            if not city_results:
                return GeocodeLookup(found=False)
            if len(address.strip()) < 4:
                return GeocodeLookup(found=False)
            top = city_results[0]
            return GeocodeLookup(
                found=True,
                latitude=round(float(top["lat"]), 6),
                longitude=round(float(top["lon"]), 6),
                display_name=str(top.get("display_name", "")),
            )

        return GeocodeLookup(found=False)
    except Exception as exc:
        logger.debug("Geocoder unavailable; skipping online lookup: %s", exc)
        return GeocodeLookup(found=None)


def evaluate_submission_trust(
    location: GeoLocation,
    analysis: AIAnalysis,
    existing_issues: list[IssueReport],
    forensics: ImageForensics | None,
    has_image: bool,
    exif_verified_radius_m: float = 250.0,
    exif_mismatch_threshold_m: float = 1000.0,
    strict_origin_verification: bool = False,
    geocode_lookup: GeocodeLookup | None = None,
) -> VerificationResult:
    """Evaluate image authenticity, origin EXIF, geocoded location validity, and reuse."""
    flags: list[str] = []
    trust_score = 75

    if not analysis.is_valid_infrastructure_issue:
        reason = analysis.rejection_reason or "Image does not show a public infrastructure issue."
        flags.append(reason)
        return VerificationResult(
            verdict=TrustVerdict.REJECTED,
            trust_score=5,
            is_valid_infrastructure_issue=False,
            is_web_or_stock_image=analysis.is_web_or_stock_image,
            has_camera_exif=bool(forensics and forensics.has_camera_exif),
            image_description_match=analysis.image_description_match,
            exif_gps_present=bool(forensics and forensics.exif_lat is not None),
            exif_latitude=forensics.exif_lat if forensics else None,
            exif_longitude=forensics.exif_lon if forensics else None,
            image_sha256=forensics.sha256 if forensics else None,
            image_phash=forensics.phash if forensics else None,
            flags=flags,
        )

    if analysis.is_web_or_stock_image:
        reason = analysis.rejection_reason or (
            "Uploaded photo appears to be a downloaded/stock/web image rather than an "
            "original on-site photograph."
        )
        flags.append(reason)
        if strict_origin_verification:
            return VerificationResult(
                verdict=TrustVerdict.REJECTED,
                trust_score=10,
                is_valid_infrastructure_issue=True,
                is_web_or_stock_image=True,
                has_camera_exif=bool(forensics and forensics.has_camera_exif),
                image_description_match=analysis.image_description_match,
                exif_gps_present=bool(forensics and forensics.exif_lat is not None),
                exif_latitude=forensics.exif_lat if forensics else None,
                exif_longitude=forensics.exif_lon if forensics else None,
                image_sha256=forensics.sha256 if forensics else None,
                image_phash=forensics.phash if forensics else None,
                flags=flags,
            )
        trust_score -= 45

    if not has_image:
        trust_score -= 20
        flags.append("No photographic evidence attached; manual field verification recommended")
        if strict_origin_verification:
            flags.append("Strict verification requires an original on-site photograph")
            return VerificationResult(
                verdict=TrustVerdict.REJECTED,
                trust_score=10,
                is_valid_infrastructure_issue=False,
                flags=flags,
            )

    if forensics is not None and not forensics.has_camera_exif and forensics.exif_lat is None:
        flags.append(
            "Photo lacks camera & GPS EXIF metadata (typical of images downloaded from search "
            "engines, screenshots, or stripped web files)"
        )
        if strict_origin_verification:
            return VerificationResult(
                verdict=TrustVerdict.REJECTED,
                trust_score=15,
                is_valid_infrastructure_issue=True,
                is_web_or_stock_image=analysis.is_web_or_stock_image,
                has_camera_exif=False,
                image_description_match=analysis.image_description_match,
                exif_gps_present=False,
                image_sha256=forensics.sha256,
                image_phash=forensics.phash,
                flags=flags,
            )
        trust_score -= 15

    geocode_verified: bool | None = geocode_lookup.found if geocode_lookup else None
    geocoded_display_name = geocode_lookup.display_name if geocode_lookup else ""

    if geocode_lookup is not None and geocode_lookup.found is False:
        flags.append(
            f"Location verification failed: '{location.address}, {location.city_zone}' could "
            "not be matched to a real geographic place"
        )
        if strict_origin_verification:
            return VerificationResult(
                verdict=TrustVerdict.REJECTED,
                trust_score=10,
                is_valid_infrastructure_issue=True,
                is_web_or_stock_image=analysis.is_web_or_stock_image,
                has_camera_exif=bool(forensics and forensics.has_camera_exif),
                geocode_verified=False,
                image_description_match=analysis.image_description_match,
                exif_gps_present=bool(forensics and forensics.exif_lat is not None),
                exif_latitude=forensics.exif_lat if forensics else None,
                exif_longitude=forensics.exif_lon if forensics else None,
                image_sha256=forensics.sha256 if forensics else None,
                image_phash=forensics.phash if forensics else None,
                flags=flags,
            )
        trust_score -= 40

    if (
        geocode_lookup is not None
        and geocode_lookup.found is True
        and geocode_lookup.latitude is not None
        and geocode_lookup.longitude is not None
        and location.latitude is not None
        and location.longitude is not None
    ):
        geo_vs_input = haversine_meters(
            geocode_lookup.latitude,
            geocode_lookup.longitude,
            location.latitude,
            location.longitude,
        )
        if geo_vs_input > 25_000.0:
            flags.append(
                f"Submitted coordinates are {geo_vs_input / 1000:.1f}km away from geocoded "
                f"address/city ({geocode_lookup.display_name[:60]})"
            )
            trust_score -= 40

    if analysis.image_description_match < 0.45:
        trust_score -= 35
        flags.append(
            f"Image-to-description consistency is low ({analysis.image_description_match:.0%})"
        )

    if (
        location.latitude is not None
        and location.longitude is not None
        and abs(location.latitude) < 1e-5
        and abs(location.longitude) < 1e-5
    ):
        trust_score -= 30
        flags.append("Suspicious (0.0, 0.0) null-island coordinates submitted")

    exif_gps_present = False
    gps_verified = False
    exif_distance_m: float | None = None
    reused_ids: list[str] = []

    if forensics is not None:
        if forensics.width < 32 or forensics.height < 32:
            trust_score -= 25
            flags.append(f"Suspiciously tiny image resolution ({forensics.width}x{forensics.height})")

        for existing in existing_issues:
            prev_ver = existing.verification
            same_sha = prev_ver.image_sha256 and prev_ver.image_sha256 == forensics.sha256
            close_phash = (
                prev_ver.image_phash
                and hamming_distance_hex(prev_ver.image_phash, forensics.phash) <= 4
                and not forensics.is_uniform_blank
            )
            if not (same_sha or close_phash):
                continue

            dist_from_existing: float | None = None
            if (
                location.latitude is not None
                and location.longitude is not None
                and existing.location.latitude is not None
                and existing.location.longitude is not None
            ):
                dist_from_existing = haversine_meters(
                    location.latitude,
                    location.longitude,
                    existing.location.latitude,
                    existing.location.longitude,
                )

            different_spot = (
                (dist_from_existing is not None and dist_from_existing > 200.0)
                or (
                    dist_from_existing is None
                    and location.address.strip().lower()
                    != existing.location.address.strip().lower()
                )
            )
            if different_spot:
                reused_ids.append(existing.issue_id)

        if reused_ids:
            trust_score -= 40
            flags.append(
                "Cross-location image reuse detected: matching photo already submitted at a "
                f"different location ({', '.join(reused_ids[:3])})"
            )

        if forensics.exif_lat is not None and forensics.exif_lon is not None:
            exif_gps_present = True
            if location.latitude is not None and location.longitude is not None:
                exif_distance_m = round(
                    haversine_meters(
                        forensics.exif_lat,
                        forensics.exif_lon,
                        location.latitude,
                        location.longitude,
                    ),
                    1,
                )
                if exif_distance_m <= exif_verified_radius_m:
                    gps_verified = True
                    trust_score += 20
                elif exif_distance_m > exif_mismatch_threshold_m:
                    trust_score -= 40
                    flags.append(
                        f"EXIF GPS mismatch: photo metadata is {exif_distance_m / 1000:.2f}km "
                        "away from reported location"
                    )
                else:
                    trust_score -= 10
                    flags.append(
                        f"EXIF GPS offset: photo metadata is {exif_distance_m:.0f}m from "
                        "reported coordinates"
                    )

    trust_score = max(0, min(100, trust_score))
    needs_review = bool(
        reused_ids
        or analysis.image_description_match < 0.45
        or (exif_distance_m is not None and exif_distance_m > exif_mismatch_threshold_m)
        or trust_score < 50
    )
    verdict = TrustVerdict.NEEDS_REVIEW if needs_review else TrustVerdict.VERIFIED

    return VerificationResult(
        verdict=verdict,
        trust_score=trust_score,
        is_valid_infrastructure_issue=True,
        is_web_or_stock_image=analysis.is_web_or_stock_image,
        has_camera_exif=bool(forensics and forensics.has_camera_exif),
        geocode_verified=geocode_verified,
        geocoded_display_name=geocoded_display_name,
        image_description_match=analysis.image_description_match,
        exif_gps_present=exif_gps_present,
        gps_verified=gps_verified,
        exif_latitude=forensics.exif_lat if forensics else None,
        exif_longitude=forensics.exif_lon if forensics else None,
        exif_distance_meters=exif_distance_m,
        image_sha256=forensics.sha256 if forensics else None,
        image_phash=forensics.phash if forensics else None,
        reused_image_issue_ids=reused_ids,
        flags=flags,
    )

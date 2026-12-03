"""Seed realistic infrastructure incident reports into the configured storage backend."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from fixforward.models import GeoLocation, IssueCreateRequest, PublicAreaType
from fixforward.services.issue_service import create_service_from_settings


def main() -> None:
    service = create_service_from_settings()
    samples = [
        IssueCreateRequest(
            reporter_name="Maya Lin",
            description="Exposed electrical wires hanging low near the elementary school crosswalk.",
            location=GeoLocation(
                address="412 Oakridge Ave, Near School Crosswalk",
                city_zone="North Ward",
                latitude=37.7815,
                longitude=-122.4112,
                public_area_type=PublicAreaType.SCHOOL_ZONE,
            ),
            image_filename="exposed_wires.jpg",
        ),
        IssueCreateRequest(
            reporter_name="Carlos Rivera",
            description="Deep pothole in the emergency ambulance lane causing heavy jolts.",
            location=GeoLocation(
                address="900 Pine St, Emergency Entrance Lane",
                city_zone="Medical District",
                latitude=37.7689,
                longitude=-122.4265,
                public_area_type=PublicAreaType.HOSPITAL_CORRIDOR,
            ),
            image_filename="pothole.jpg",
        ),
        IssueCreateRequest(
            reporter_name="Priya Patel",
            description="Broken streetlight leaving the bus transit shelter completely dark at night.",
            location=GeoLocation(
                address="500 Market St, Eastbound Bus Bay",
                city_zone="Downtown",
                latitude=37.7897,
                longitude=-122.4014,
                public_area_type=PublicAreaType.TRANSIT_HUB,
            ),
            image_filename="broken_streetlight.jpg",
        ),
        IssueCreateRequest(
            reporter_name="Jordan Brooks",
            description="Overflowing garbage bins spilling waste across the park trail.",
            location=GeoLocation(
                address="120 Riverside Pkwy, North Pedestrian Path",
                city_zone="West End",
                latitude=37.7694,
                longitude=-122.4862,
                public_area_type=PublicAreaType.PARK,
            ),
            image_filename="overflowing_garbage.jpg",
        ),
    ]

    for req in samples:
        issue = service.create_issue(req)
        print(
            f"Created {issue.issue_id}: {issue.ai_analysis.issue_category.value} "
            f"[{issue.priority_score}/100 {issue.priority_tier.value}] -> "
            f"{issue.assigned_department.value}"
        )


if __name__ == "__main__":
    main()


"""AWS: the Price List Query API for EC2 (needs the `aws` extra, AWS credentials and SERVECHECK_AWS_ENABLED=true).

The data is public, but the Query API still signs requests (IAM permission pricing:GetProducts). It is opt-in so a
developer's AWS credentials are never used by surprise. The public bulk price file needs no credentials but is about
500 MB per region, too large to fetch on a schedule.
Docs: https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_pricing_GetProducts.html
"""

from __future__ import annotations

import importlib.util
import json
from decimal import Decimal, InvalidOperation

from ..config import Settings
from ..pricing import Offer
from .base import FetchContext, Provider

# Instance type -> (ServeRoofline key, GPUs). EC2 has no GPU-model attribute, so this table is the mapping.
INSTANCES: dict[str, tuple[str, int]] = {
    "p5.4xlarge": ("h100", 1),
    "p5.48xlarge": ("h100", 8),
    "p5e.48xlarge": ("h200", 8),
    "p5en.48xlarge": ("h200", 8),
    "p6-b200.48xlarge": ("b200", 8),
    "p4de.24xlarge": ("a100", 8),
    "g6e.xlarge": ("l40s", 1),
    "g6e.12xlarge": ("l40s", 4),
    "g6e.48xlarge": ("l40s", 8),
    "g6.xlarge": ("l4", 1),
    "g6.12xlarge": ("l4", 4),
    "g6.48xlarge": ("l4", 8),
}


def filters(region: str) -> list[dict[str, str]]:
    term = [
        ("regionCode", region),
        ("operatingSystem", "Linux"),
        ("tenancy", "Shared"),
        ("preInstalledSw", "NA"),
        ("capacitystatus", "Used"),
        ("licenseModel", "No License required"),
        # Without it, each P instance also returns a Capacity Block product priced at $0.00.
        ("marketoption", "OnDemand"),
    ]
    return [{"Type": "ANY_OF", "Field": "instanceType", "Value": ",".join(INSTANCES)}] + [
        {"Type": "TERM_MATCH", "Field": f, "Value": v} for f, v in term
    ]


def parse_price_item(raw: str) -> tuple[str, str, float] | None:
    """(instance type, region, USD/hour) from one PriceList entry (a JSON string), or None."""
    try:
        item = json.loads(raw)
        attrs = item["product"]["attributes"]
        instance = attrs["instanceType"]
        if instance not in INSTANCES:
            return None
        for term in item["terms"]["OnDemand"].values():
            for dim in term["priceDimensions"].values():
                if dim.get("unit") == "Hrs":
                    usd = Decimal(dim["pricePerUnit"]["USD"])
                    if usd > 0:
                        return instance, attrs.get("regionCode", ""), float(usd)
    except (KeyError, TypeError, ValueError, InvalidOperation, json.JSONDecodeError):
        return None
    return None


class AWS(Provider):
    id = "aws"
    name = "AWS"
    docs_url = "https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_pricing_GetProducts.html"
    terms_url = "https://aws.amazon.com/service-terms/"

    def missing_requirement(self, settings: Settings) -> str | None:
        if not settings.aws_enabled:
            return "SERVECHECK_AWS_ENABLED=true"
        if importlib.util.find_spec("boto3") is None:
            return "the aws extra (uv sync --extra aws in backend/, or an image built with EXTRAS=aws)"
        return None

    def _products(self, region: str) -> list[str]:  # pragma: no cover - needs AWS credentials
        import boto3  # noqa: PLC0415 - optional dependency

        client = boto3.client("pricing", region_name="us-east-1")
        out: list[str] = []
        for page in client.get_paginator("get_products").paginate(
            ServiceCode="AmazonEC2", FormatVersion="aws_v1", Filters=filters(region), MaxResults=100
        ):
            out += page.get("PriceList", [])
        return out

    def fetch(self, ctx: FetchContext) -> list[Offer]:
        offers: dict[str, Offer] = {}  # cheapest region per instance type
        for region in ctx.settings.aws_region_list:
            for raw in self._products(region):
                parsed = parse_price_item(raw)
                if parsed is None:
                    continue
                instance, reg, usd = parsed
                key, n = INSTANCES[instance]
                o = self.offer(ctx, gpu_key=key, instance=instance, num_gpus=n, hourly_usd=usd, region=reg or region)
                if instance not in offers or usd < offers[instance].hourly_usd:
                    offers[instance] = o
        return sorted(offers.values(), key=lambda o: (o.gpu_key, o.num_gpus, o.hourly_usd))

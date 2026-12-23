"""Turns database rows into the public card shapes. Cards carry only what a list needs (about 700 bytes each)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from saudaro_api.schemas_m2 import (
    CardStore,
    ImageUrls,
    Moq,
    NamedSlug,
    PriceOut,
    ProductCard,
    StoreCard,
)
from saudaro_api.storage import Storage

SIZE_NAMES = {1200: "large", 600: "medium", 240: "thumb"}


def image_urls(storage: Storage, base: str) -> ImageUrls:
    """`base` is the stored path without size or extension; each size is its own WebP file."""
    return ImageUrls(
        large=storage.public_url(f"{base}-1200.webp"),
        medium=storage.public_url(f"{base}-600.webp"),
        thumb=storage.public_url(f"{base}-240.webp"),
    )


def lead_days(low: int | None, high: int | None) -> list[int] | None:
    if low is None and high is None:
        return None
    return [low if low is not None else high or 0, high if high is not None else low or 0]


def years_since(moment: datetime | None) -> int:
    if moment is None:
        return 0
    return max((datetime.now(UTC) - moment).days // 365, 0)


def product_card(row: Any, storage: Storage) -> ProductCard:
    return ProductCard(
        id=row.id,
        slug=row.slug,
        title=row.title,
        image=image_urls(storage, row.image_path) if row.image_path else None,
        category=NamedSlug(slug=row.category_slug, name=row.category_name),
        store=CardStore(slug=row.store_slug, name=row.store_name, country=row.store_country, level=row.store_level),
        moq=Moq(qty=row.moq_qty, unit=row.moq_unit) if row.moq_qty is not None and row.moq_unit else None,
        lead_time_days=lead_days(row.lead_time_min_days, row.lead_time_max_days),
        incoterm=row.incoterms[0] if row.incoterms else None,
        loading_port=row.loading_port,
        price=PriceOut(
            currency=row.price_currency,
            min=row.price_min,
            max=row.price_max,
            negotiable=row.price_negotiable,
            on_request=row.price_on_request,
        ),
    )


def rate(value: Decimal | None) -> Decimal | None:
    return value


def store_card(row: Any, storage: Storage) -> StoreCard:
    return StoreCard(
        slug=row.slug,
        name=row.display_name,
        city=row.city,
        country=row.country,
        main_products=row.main_products,
        level=row.level,
        years_on_saudaro=years_since(row.member_since),
        response_rate=row.response_rate,
        on_time_rate=row.on_time_rate,
        logo=storage.public_url(row.logo_path) if row.logo_path else None,
    )

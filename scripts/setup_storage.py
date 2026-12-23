"""Create the Storage buckets the API needs (safe to run twice).

    uv run python scripts/setup_storage.py

public-media  public read: product pictures, logos and covers (already re-encoded to WebP by the API)
private-docs  private: product documents and store certificates, opened only through 60 second signed links
kyc-docs      private: verification papers, stored encrypted; only the API's service key can read them

Uses SUPABASE_URL and SUPABASE_SERVICE_KEY from .env. The key is only sent to your own Supabase project.
"""

import asyncio

import httpx
from dotenv import dotenv_values

BUCKETS = {
    "public-media": {"public": True, "file_size_limit": 6 * 1024 * 1024, "allowed_mime_types": ["image/webp"]},
    "private-docs": {
        "public": False,
        "file_size_limit": 11 * 1024 * 1024,
        "allowed_mime_types": ["application/pdf", "image/jpeg", "image/png"],
    },
    "deal-files": {"public": False, "file_size_limit": 21 * 1024 * 1024},
    "kyc-docs": {
        "public": False,
        "file_size_limit": 11 * 1024 * 1024,
        "allowed_mime_types": ["application/octet-stream"],
    },
}


async def main() -> None:
    env = dotenv_values(".env")
    url, key = env.get("SUPABASE_URL"), env.get("SUPABASE_SERVICE_KEY")
    if not url or not key:
        raise SystemExit("Set SUPABASE_URL and SUPABASE_SERVICE_KEY in .env first.")
    headers = {"apikey": key} if key.startswith("sb_") else {"apikey": key, "Authorization": f"Bearer {key}"}
    async with httpx.AsyncClient(base_url=url.rstrip("/") + "/storage/v1", headers=headers, timeout=20) as client:
        for name, options in BUCKETS.items():
            response = await client.post("/bucket", json={"id": name, "name": name, **options})
            if response.status_code in (200, 201):
                print(f"created  {name}")
            elif response.status_code == 409 or "already exists" in response.text.lower():
                update = await client.put(f"/bucket/{name}", json=options)
                print(f"kept     {name} (settings {'updated' if update.is_success else 'unchanged'})")
            else:
                raise SystemExit(f"Could not create {name}: HTTP {response.status_code}")


if __name__ == "__main__":
    asyncio.run(main())

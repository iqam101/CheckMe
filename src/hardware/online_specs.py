import re
import socket
import urllib.parse
from typing import Any, Dict

# Manufacturer support portals. These are stable, official entry points - the app links
# the user to the vendor's own page for their model rather than restating specifications
# it cannot verify.
VENDOR_PORTALS = {
    "Dell": "https://www.dell.com/support/home/en-us/product-support/servicetag/{service_tag}/overview",
    "Lenovo": "https://pcsupport.lenovo.com/search?query={query}",
    "HP": "https://support.hp.com/us-en/drivers/search?q={query}",
    "ASUS": "https://www.asus.com/support/",
    "Acer": "https://www.acer.com/us-en/support",
    "Apple": "https://support.apple.com/specs",
    "MSI": "https://www.msi.com/support",
    "Samsung": "https://www.samsung.com/us/support/",
    "Gigabyte": "https://www.gigabyte.com/Support",
    "Microsoft Surface": "https://support.microsoft.com/surface",
    "Dynabook / Toshiba": "https://support.dynabook.com/",
}

BRAND_ALIASES = [
    ("dell", "Dell"),
    ("lenovo", "Lenovo"),
    ("hewlett", "HP"),
    ("hp", "HP"),
    ("asus", "ASUS"),
    ("acer", "Acer"),
    ("apple", "Apple"),
    ("toshiba", "Dynabook / Toshiba"),
    ("dynabook", "Dynabook / Toshiba"),
    ("surface", "Microsoft Surface"),
    ("microsoft", "Microsoft Surface"),
    ("msi", "MSI"),
    ("samsung", "Samsung"),
    ("gigabyte", "Gigabyte"),
]


def is_internet_available(timeout: float = 1.5) -> bool:
    """Check for an active internet connection without blocking for long."""
    for host, port in (("1.1.1.1", 53), ("8.8.8.8", 53)):
        sock = None
        try:
            sock = socket.create_connection((host, port), timeout=timeout)
            return True
        except OSError:
            continue
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
    return False


def clean_brand_name(brand: str) -> str:
    """Normalise an OEM manufacturer string to a plain brand name."""
    raw = str(brand or "").strip()
    lowered = raw.lower()
    for needle, name in BRAND_ALIASES:
        if needle in lowered:
            return name
    return raw or "Unknown"


def get_manufacturer_portal_url(brand: str, model: str, serial: str = "") -> str:
    """Build the official support URL for this exact machine."""
    clean_brand = clean_brand_name(brand)
    query = urllib.parse.quote_plus(f"{model}".strip())

    template = VENDOR_PORTALS.get(clean_brand)
    if template:
        # Dell's service-tag URL goes straight to this machine's own support page.
        if clean_brand == "Dell":
            tag = re.sub(r"[^A-Za-z0-9]", "", serial or "")
            if tag and tag.upper() not in ("NA", "NOTREPORTED"):
                return template.format(service_tag=tag, query=query)
            return f"https://www.dell.com/support/home/en-us/search?q={query}"
        return template.format(query=query, service_tag="")

    search = urllib.parse.quote_plus(f"{clean_brand} {model} specifications support".strip())
    return f"https://duckduckgo.com/?q={search}"


def fetch_online_model_specs(brand: str, model: str, sku: str = "", serial: str = "") -> Dict[str, Any]:
    """Build the manufacturer support reference for the detected machine.

    This deliberately reports no manufacturer specification table. The previous version
    shipped a five-model lookup table and, for anything not in it, synthesised a
    "factory baseline" of generic text ("Factory Intel Core / AMD Ryzen Architecture",
    "Standard Portable Chassis"). Those values were invented, indistinguishable from
    measured data, and wrong for most machines - so the app now links to the vendor's
    own specification page instead of guessing at its contents.
    """
    clean_brand = clean_brand_name(brand)
    clean_model = str(model or "").strip() or "Unknown"
    full_name = f"{clean_brand} {clean_model}".strip()

    online = is_internet_available()

    return {
        "is_online": online,
        "status_badge": "Internet connected" if online else "Offline",
        "brand": clean_brand,
        "model": clean_model,
        "full_name": full_name,
        "sku": sku or "Not reported",
        "serial": serial or "Not reported",
        "official_support_url": get_manufacturer_portal_url(brand, clean_model, serial),
        "note": (
            "CheckMe reports only what it measures on this machine. Factory specification "
            "sheets, regional variants and optional configurations live on the "
            "manufacturer's own support pages, which are linked above."
        ),
    }

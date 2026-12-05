"""Download public Indian GST PDFs into data/raw/ with manual fallback logging."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "ai"))

import httpx
from app.core.logging import get_logger, setup_logging

setup_logging("INFO")
logger = get_logger("download_sources")

# Official portal pages where CBIC / GST Council host public GST Acts, Rules, and Circulars.
MANUAL_SOURCES: dict[str, str] = {
    "cgst_act_2017.pdf": "https://www.cbic-gst.gov.in/cgst-act.html",
    "igst_act_2017.pdf": "https://www.cbic-gst.gov.in/igst-act.html",
    "cgst_rules_2017.pdf": "https://www.cbic-gst.gov.in/cgst-rules.html",
    "gst_circulars.pdf": "https://taxinformation.cbic.gov.in/",
}


def download_all(raw_dir: Path = ROOT / "data" / "raw") -> None:
    """Check data/raw/ and log any missing GST PDFs with official portal links."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    existing = {p.name for p in raw_dir.glob("*.pdf")}
    if existing:
        logger.info("existing_pdfs_found", extra={"extra_fields": {"files": sorted(existing)}})

    for filename, portal_url in MANUAL_SOURCES.items():
        target = raw_dir / filename
        if target.exists():
            continue
        try:
            resp = httpx.get(portal_url, follow_redirects=True, timeout=10.0)
            if resp.headers.get("content-type", "").startswith("application/pdf"):
                target.write_bytes(resp.content)
                logger.info("downloaded_pdf", extra={"extra_fields": {"file": filename}})
                continue
        except httpx.HTTPError as exc:
            logger.warning(
                "download_failed_manual_required",
                extra={"extra_fields": {"file": filename, "portal": portal_url, "error": str(exc)}},
            )
            continue

        logger.warning(
            "manual_download_required",
            extra={
                "extra_fields": {
                    "file": filename,
                    "portal": portal_url,
                    "target_dir": str(raw_dir),
                }
            },
        )


if __name__ == "__main__":
    download_all()

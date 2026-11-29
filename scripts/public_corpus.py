"""Acquire actual published MedTech PDFs. No fixture PDF is generated.

The manifest records exact URLs, content digests and scope. Re-fetch mode fails
on changed source bytes rather than silently treating a revision as the same PDF.
"""

import argparse
import concurrent.futures
import hashlib
import io
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
SEEDS = [
    (
        "pmcf_evaluation",
        "PMCF evaluation report template",
        "pmcf_report_template",
        "https://health.ec.europa.eu/system/files/2020-09/md_mdcg_2020_8_guidance_pmcf_evaluation_report_en_0.pdf",
    ),
    (
        "pmcf_plan",
        "PMCF plan template",
        "pmcf_plan_template",
        "https://health.ec.europa.eu/system/files/2020-09/md_mdcg_2020_7_guidance_pmcf_plan_template_en_0.pdf",
    ),
    (
        "psur",
        "PSUR guidance and template",
        "psur_guidance_template",
        "https://health.ec.europa.eu/document/download/a7df24c3-d4a3-4218-a8e0-726febfa01c2_en?filename=mdcg_2022-21_en.pdf",
    ),
    (
        "sscp_guidance",
        "SSCP guidance and template",
        "sscp_guidance_template",
        "https://health.ec.europa.eu/document/download/5f082b2f-8d51-495c-9ab9-985a9f39ece4_en?filename=md_mdcg_2019_9_sscp_en.pdf",
    ),
    (
        "cear",
        "Clinical evaluation assessment report template",
        "clinical_evaluation_assessment_template",
        "https://health.ec.europa.eu/document/download/02f50abc-91db-4ad9-b137-6ffedb690716_en?filename=md_2020-13-cea-report-template_en.pdf",
    ),
    (
        "darco",
        "DARCO headed cannulated screw surgical technique",
        "surgical_technique",
        "https://www.stryker.com/content/dam/stryker/foot-and-ankle/products/darco/resources/Darco-Headed-Cannulated-Screw-Operative-Technique.pdf",
    ),
    (
        "advanta",
        "Advanta Dx COVID-19 EASE assay IFU",
        "ivd_ifu",
        "https://www.fda.gov/media/156096/download",
    ),
    (
        "ssed_restylane",
        "Restylane Contour SSED",
        "pma_safety_effectiveness",
        "https://www.accessdata.fda.gov/cdrh_docs/pdf14/P140029S054B.pdf",
    ),
    (
        "ssed_molecular",
        "Molecular diagnostic SSED P240040",
        "pma_safety_effectiveness",
        "https://www.accessdata.fda.gov/cdrh_docs/pdf24/P240040B.pdf",
    ),
    (
        "de_novo",
        "De Novo classification review K123422",
        "de_novo_review",
        "https://www.accessdata.fda.gov/cdrh_docs/reviews/K123422.pdf",
    ),
    (
        "510k",
        "VIVIX-S 1751S 510(k) clearance and summary",
        "510k_summary",
        "https://www.accessdata.fda.gov/cdrh_docs/pdf24/K241125.pdf",
    ),
    (
        "bd_facs",
        "BD FACS Sample Prep Assistant III user guide",
        "operator_manual",
        "https://www.bdbiosciences.com/content/dam/bdb/product_assets/product_pdf/instruments/pdf_0/23-10990.pdf",
    ),
    (
        "philips_config",
        "Philips IntelliVue configuration guide",
        "configuration_manual",
        "https://www.documents.philips.com/assets/Instruction%20for%20Use/20220223/51414b09bd404c5ba256ae4501365f69.pdf?feed=ifu_docs_feed",
    ),
    (
        "cryo_ifu",
        "Boston Scientific classic cryoablation needle IFU",
        "multilingual_ifu",
        "https://www.bostonscientific.com/content/dam/elabeling/pi/classic-needle/51441618-01B_CLASSICNEEDLE_IFU_ML_s.pdf",
    ),
    (
        "guardian_addendum",
        "IntelliVue GuardianSoftware IFU addendum",
        "ifu_addendum",
        "https://www.documents.philips.com/assets/Instruction%20for%20Use/20250303/c5344bca7bc0458a8a9db29500cce127.pdf?feed=ifu_docs_feed",
    ),
    (
        "lisa_sscp",
        "LISA implants patient SSCP",
        "manufacturer_sscp",
        "https://backbone.pro/wp-content/uploads/2024/03/SSCP-2022-V05_Patients_EN.pdf",
    ),
    (
        "dental_sscp",
        "Adin dental implants and abutments SSCP",
        "manufacturer_sscp",
        "https://www.adin-implants.com/wp-content/uploads/2025/06/SSCP-IMP-rev.2-English.pdf",
    ),
    (
        "implant_card",
        "M.scio implant card completion instructions",
        "implant_card_instructions",
        "https://www.miethke.com/fileadmin/user_upload/user_upload/Downloads/Sensortechnologie/Mscio_1123/IC-IFC_M.scio_DE_EN_FR_ES_PT_IT_NL_V02_WEB.pdf",
    ),
    (
        "protocol_predict",
        "PREDICT neurostimulator clinical protocol",
        "clinical_protocol",
        "https://cdn.clinicaltrials.gov/large-docs/01/NCT02169401/Prot_000.pdf",
    ),
    (
        "protocol_sca",
        "Improve SCA clinical investigation plan",
        "clinical_protocol",
        "https://cdn.clinicaltrials.gov/large-docs/21/NCT02099721/Prot_001.pdf",
    ),
    (
        "sap_sca",
        "Improve SCA statistical analysis plan",
        "statistical_analysis_plan",
        "https://cdn.clinicaltrials.gov/large-docs/21/NCT02099721/SAP_000.pdf",
    ),
    (
        "knee_prices",
        "Stryker India knee implant price and registration schedule",
        "device_price_registration_schedule",
        "https://www.stryker.com/content/dam/stryker/in/legal/Knee%20final%20form%20VI%20dt.%2001.12.2023.pdf",
    ),
    (
        "iso_certificate",
        "Medtronic EN ISO 13485 certificate",
        "qms_certificate",
        "https://www.medtronic.com/content/dam/medtronic-wide/public/western-europe/employee-support-services/communications/zertifikate_en_iso_13485_2016_de_de.pdf",
    ),
    (
        "powerload_doc",
        "Stryker Power-LOAD declaration of conformity",
        "declaration_of_conformity",
        "https://techweb.stryker.com/EU_Declaration_of_Conformity/DOC-32RevC_6390.pdf",
    ),
    (
        "powerpro_doc",
        "Stryker Power-PRO declaration of conformity",
        "declaration_of_conformity",
        "https://techweb.stryker.com/EU_Declaration_of_Conformity/DOC-61RevB_6506.pdf",
    ),
    (
        "powerpro2_doc",
        "Stryker Power-PRO 2 declaration of conformity",
        "scanned_declaration_of_conformity",
        "https://techweb.stryker.com/EU_Declaration_of_Conformity/M0000004885RevAA_6507.pdf",
    ),
    (
        "stretcher_doc",
        "Stryker Prime stretcher declaration of conformity",
        "scanned_declaration_of_conformity",
        "https://techweb.stryker.com/EU_Declaration_of_Conformity/DOC-67RevE_1105.pdf",
    ),
    (
        "reprocessing",
        "J&J non-sterile surgical spine instrument instructions",
        "reprocessing_ifu",
        "https://www.jnjmedtech.com/sites/default/files/user_uploaded_assets/pdf_assets/2020-05/eIFU-0902-90-044%20IFU%20NON-STERILE%20SURGICAL%20SPINE.pdf",
    ),
    (
        "drill_ifu",
        "Avalign drill bit IFU and reprocessing revision C",
        "reprocessing_ifu",
        "https://www.avalign.com/ifu/RD_IFU-0004_C.pdf",
    ),
    (
        "licence_fee",
        "Health Canada medical device licence fee form",
        "licence_fee_form",
        "https://www.canada.ca/content/dam/hc-sc/documents/services/drugs-health-products/medical-devices/application-information/forms/medical-device-application-fee-form-eng.pdf",
    ),
    (
        "canada_doc",
        "Health Canada declaration of conformity template",
        "declaration_template",
        "https://www.canada.ca/content/dam/hc-sc/documents/services/drugs-health-products/medical-devices/application-information/forms/declaration-of-conformity.pdf",
    ),
    (
        "foreign_risk",
        "Health Canada foreign risk notification form",
        "foreign_risk_notification_form",
        "https://www.canada.ca/content/dam/hc-sc/documents/services/drugs-health-products/reports-publications/medeffect-canada/foreign-risk-notification-medical-devices-form.pdf",
    ),
    (
        "fsn_explainer",
        "MHRA field safety notice explainer",
        "safety_notice_explainer",
        "https://assets.publishing.service.gov.uk/media/684ac60431f1fc7d0801ab76/FSN_flyer_02.05.2025.pdf",
    ),
    (
        "inspection",
        "FDA OMDRHI post-inspection resources",
        "inspection_resources",
        "https://www.fda.gov/media/183077/download",
    ),
    (
        "risk_training",
        "FDA risk management and TPLC training",
        "risk_management_training",
        "https://www.fda.gov/media/150416/download",
    ),
    (
        "cover_sheet",
        "FDA 510(k) cover sheet memorandum",
        "regulatory_review_checklist",
        "https://www.fda.gov/media/75531/download",
    ),
    (
        "qms_guidance",
        "FDA quality systems guidance",
        "qms_guidance",
        "https://www.fda.gov/media/142959/download",
    ),
    (
        "biocompatibility",
        "FDA chemical analysis biocompatibility draft guidance",
        "biocompatibility_guidance",
        "https://www.fda.gov/media/181952/download",
    ),
    (
        "amulet_ifu",
        "Amplatzer Amulet IFU",
        "implant_ifu",
        "https://www.accessdata.fda.gov/cdrh_docs/pdf20/P200049C.pdf",
    ),
    (
        "mdcg_work",
        "MDCG work programme January 2025",
        "regulatory_work_programme",
        "https://health.ec.europa.eu/document/download/f588a5c8-57af-48aa-808f-1d9c02f4925a_en?filename=mdcg_ongoing-guidance.pdf",
    ),
]
HUBS = [
    (
        "FDA IVD molecular documents",
        "https://www.fda.gov/medical-devices/covid-19-emergency-use-authorizations-medical-devices/in-vitro-diagnostics-euas-molecular-diagnostic-tests-sars-cov-2",
    ),
    (
        "FDA IVD antigen documents",
        "https://www.fda.gov/medical-devices/covid-19-emergency-use-authorizations-medical-devices/in-vitro-diagnostics-euas-antigen-diagnostic-tests-sars-cov-2",
    ),
    (
        "Electronic submission templates",
        "https://www.fda.gov/medical-devices/how-study-and-market-your-device/estar-program",
    ),
    ("Reprocessing instructions", "https://www.avalign.com/ifu.php"),
    (
        "Device declarations of conformity",
        "https://techweb.stryker.com/EU_Declaration_of_Conformity/",
    ),
    (
        "Health Canada medical device forms",
        "https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/application-information/forms.html",
    ),
]


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=40) as response:
        data = response.read(80 * 1024 * 1024 + 1)
        if len(data) > 80 * 1024 * 1024:
            raise ValueError("size limit")
        return data, response.geturl()


def classify(title):
    for name, pattern in [
        ("electronic_submission_template", r"\bestar\b|\bprestar\b"),
        ("hcp_fact_sheet", r"fact sheet.*(?:health|provider)"),
        ("patient_fact_sheet", r"fact sheet.*patient|fact sheet.*individual"),
        ("authorization_letter", r"letter|authorization"),
        ("quick_reference", r"quick|reference guide"),
        ("reprocessing_ifu", r"reprocessing|cleaning|steril|revision"),
        ("ivd_ifu", r"instructions|\bifu\b|package insert"),
        ("declaration_of_conformity", r"declaration|conformity|power.pro|stretcher"),
        ("device_report_form", r"report|form"),
    ]:
        if re.search(pattern, title, re.I):
            return name
    return "medical_device_document"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=100)
    parser.add_argument("--fetch-manifest", action="store_true")
    args = parser.parse_args()
    out = ROOT / "corpus/medtech_public"
    results = ROOT / "results/medtech"
    out.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    manifest_path = results / "sources.json"
    if args.fetch_manifest:
        sources = json.loads(manifest_path.read_text())
        for source in sources:
            path = ROOT / source["path"]
            data = path.read_bytes() if path.exists() else fetch(source["url"])[0]
            if hashlib.sha256(data).hexdigest() != source["sha256"]:
                raise ValueError(source["id"] + " source changed")
            path.write_bytes(data)
            print(source["id"], "verified", flush=True)
        return
    candidates = [dict(key=k, title=t, family=f, url=u, source_page=u) for k, t, f, u in SEEDS]
    failures = []
    groups = defaultdict(list)
    for title, url in HUBS:
        try:
            data, final = fetch(url)
            soup = BeautifulSoup(data, "html.parser")
            for link in soup.find_all("a", href=True):
                target = urllib.parse.urljoin(final, link["href"])
                if not re.search(r"\.pdf(?:$|[?#])|/media/\d+/download", target, re.I):
                    continue
                name = link.get_text(" ", strip=True) or title
                if re.search(
                    r"Spanish|French|German|Chinese|Vietnamese|terms.of.sale|privacy", name, re.I
                ):
                    continue
                family = classify(name + " " + title)
                groups[(urllib.parse.urlsplit(target).hostname, family)].append(
                    dict(
                        key="discovered",
                        title=name[:250],
                        family=family,
                        url=target,
                        source_page=url,
                    )
                )
        except Exception as exc:
            failures.append(dict(url=url, error=str(exc)[:200]))
    while any(groups.values()):
        for group in groups.values():
            if group:
                candidates.append(group.pop(0))
    seen_urls = set()
    candidates = [x for x in candidates if not (x["url"] in seen_urls or seen_urls.add(x["url"]))]
    (results / "candidates.json").write_text(json.dumps(candidates, indent=2))

    def acquire(candidate):
        try:
            destination = out / (
                hashlib.sha256(candidate["url"].encode()).hexdigest()[:16] + ".pdf"
            )
            data, final = (
                (destination.read_bytes(), candidate["url"])
                if destination.exists()
                else fetch(candidate["url"])
            )
            if b"%PDF-" not in data[:1024]:
                raise ValueError("not a PDF response")
            document = PdfReader(io.BytesIO(data))
            if document:
                if document.is_encrypted or not len(document.pages):
                    raise ValueError("locked or empty PDF")
                first = " ".join(
                    document.pages[i].extract_text() for i in range(min(3, len(document.pages)))
                )
                if len(first) > 300 and not re.search(
                    r"\b(the|and|for|device|clinical|medical|patient|instructions|please wait)\b",
                    first,
                    re.I,
                ):
                    raise ValueError("no English text in sampled opening pages")
                destination.write_bytes(data)
                return {
                    **candidate,
                    "final_url": final,
                    "path": str(destination.relative_to(ROOT)),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "bytes": len(data),
                    "pages": len(document),
                    "opening_text_hint": first[:180],
                    "synthetic": False,
                    "acquired_at": datetime.now(UTC).isoformat(),
                }, None
        except Exception as exc:
            return None, dict(url=candidate["url"], error=str(exc)[:200])

    sources, hashes = [], set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        # Bounded batches prevent downloading thousands of extra FDA documents.
        for start in range(0, len(candidates), 18):
            for entry, failure in pool.map(acquire, candidates[start : start + 18]):
                if failure:
                    failures.append(failure)
                elif entry["sha256"] not in hashes and len(sources) < args.target:
                    hashes.add(entry["sha256"])
                    entry["id"] = f"M{len(sources) + 1:03}"
                    sources.append(entry)
                    print(entry["id"], entry["family"], entry["pages"], flush=True)
            manifest_path.write_text(json.dumps(sources, indent=2))
            (results / "download_failures.json").write_text(json.dumps(failures, indent=2))
            if len(sources) >= args.target:
                break
    print(
        "COMPLETE",
        len(sources),
        "PDFs",
        sum(x["pages"] for x in sources),
        "source pages",
        flush=True,
    )


if __name__ == "__main__":
    main()

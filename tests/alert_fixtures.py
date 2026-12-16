"""Synthetic incident evidence for tests of the subscriber alert workflow."""


def paired_sources(article):
    urls = [article, "https://independent.example/incident"]
    sources = [{"url": url, "evidenceRole": "incident_evidence", "openedByVerifier": True,
                "independenceGroup": group, "supports": ["A fictional port reported a service disruption."],
                "contradicts": []} for url, group in zip(urls, ["operator", "independent newsroom"])]
    return {"source_url": article, "proposed_fields": {"referenceUrls": urls},
            "evidence": {"sourceRoleVersion": 1, "sources": sources}}

# Dataset documentation

The [source register](dataset-sources.md) records NAVER Clova AI CORD v2 under CC BY 4.0, publisher release, pinned test-shard hash, derived mappings and access restrictions. The [dataset card](dataset-card.md) reports task-specific label coverage. Prepared counts are 29 development images, 99 real CORD receipts, 24 fictional Pakistani-style receipts and 24 controlled robustness images. Of 176 total images, 147 belong to 135 evaluation families. The 24 robustness images represent 12 pairs. Phase 14 has six separately frozen, fresh fictional receipts.

Use [preparation commands](dataset-preparation.md) to reproduce manifests locally. CORD was retained from the publisher’s test split, with one image excluded before evaluation for exceeding the upload size limit. SROIE was considered and contributes no records. ReceiptIQ maps source annotation fields and keeps unsupported targets out of metric denominators. English OCR and Indonesian source annotations limit interpretation.

Original Phase 13 output is archived under evaluation/results/phase13-v1.json. Phase 14 repeats the previously examined corpus and separately measures six fresh fictional fixtures. It does not replace Phase 13. Raw external images, annotations and per-receipt predictions remain outside Git. [Phase 13 protocol](phase13-evaluation-protocol.md) · [Phase 14 report](phase14-evaluation.md)

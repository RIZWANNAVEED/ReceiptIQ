# ReceiptIQ dataset source register

Source and license checks were performed on **2026-12-04**. The prepared corpus uses one public receipt source and two sets of project-generated fixtures.

| Source | Publisher and edition | Access and terms | Phase 12 use |
| --- | --- | --- | --- |
| CORD v2 | NAVER Clova AI, release v2.0.0 dated 2022-07-20. Publisher distribution revision `7f0115a4b758a71d6473b8d085751692da2fef98`. | The publisher documents **Creative Commons Attribution 4.0 International** and links its public dataset distribution. The license permits sharing and adaptation with attribution, a license link and an indication of changes. Privacy and other rights can still apply. | Downloaded the official test shard only, **234,202,795 bytes**. Used 99 of 100 records. Local archive, source annotations, normalized text and images stay outside Git. |
| ICDAR 2019 SROIE | Zheng Huang and colleagues, ICDAR 2019 Robust Reading Competition. | The official downloads page requires RRC registration. The paper and tasks document English receipt regions, transcripts and company/date/address/total fields. The browsable organizer page did not expose the gated file or its terms. | **0 bytes and 0 records**. An independently republished copy was outside the selected source policy. |
| ReceiptIQ development fixtures | ReceiptIQ project, existing Phases 2–11 numbered receipt examples, variants, scenes and category fixtures. | Project-generated fictional data for coursework. Existing repository terms apply to those assets. | 29 development images, retaining their original paths and labels. |
| ReceiptIQ synthetic v1 | ReceiptIQ project, new fictional Pakistan-style receipts and directed variants. | Original project-generated materials for local academic evaluation. Users can reproduce fixtures from the project script. Font rendering uses the locked Pillow Aileron and OpenCV Hershey resources. The project has not issued a separate public data license. | 24 held-out receipts and 24 paired-robustness images from 12 further receipts. |

## CORD attribution and integrity

Park, Seunghyun, Seung Shin, Bado Lee, Junyeop Lee, Jaeheung Surh, Minjoon Seo and Hwalsuk Lee. *CORD: A Consolidated Receipt Dataset for Post-OCR Parsing*. Document Intelligence Workshop at NeurIPS, 2019. The release is published by NAVER Clova AI. ReceiptIQ preserves the source archive. The local adapter reconstructs OCR reading order, maps selected labels, parses decimal values, and retains menu ancestry and source annotation references. The public frozen manifest contains only technical metadata.

The pinned publisher test shard is `test-00000-of-00001-9c204eb3f4e11791.parquet`. The publisher's SHA-256 is `51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7`, verified locally. Publisher split sizes are 800 train, 100 validation and 100 test. Phase 12 fetched the 100 test rows and kept their source split. The archive contains Indonesian receipt images, annotated text regions and hierarchical menu and amount labels. Merchant, date, receipt-number, currency and ReceiptIQ expense categories lack official structured reference labels in this distribution.

[Publisher release and data specification](https://github.com/clovaai/cord) · [Pinned NAVER test shard](https://huggingface.co/datasets/naver-clova-ix/cord-v2/blob/7f0115a4b758a71d6473b8d085751692da2fef98/data/test-00000-of-00001-9c204eb3f4e11791.parquet) · [Paper](https://openreview.net/forum?id=SJl3z659UH) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

## SROIE decision

Use the organizer’s registration process and verify the available file and applicable usage terms before proposing an additional version of the ReceiptIQ manifest. Huang et al., *ICDAR2019 Competition on Scanned Receipt OCR and Information Extraction*, describes the receipt collection and three tasks. Published corpus counts and counts in downstream distributions can differ, so no external row count is recorded as prepared data for this source.

[Official downloads](https://rrc.cvc.uab.cat/?ch=13&com=downloads) · [Official task descriptions](https://rrc.cvc.uab.es/?ch=13&com=tasks) · [Competition paper](https://arxiv.org/abs/2103.10213)

[Pillow bundled font documentation](https://pillow.readthedocs.io/en/stable/reference/ImageFont.html#PIL.ImageFont.load_default)

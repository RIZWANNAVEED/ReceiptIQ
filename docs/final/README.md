# Final documentation package

- [Editable technical report](ReceiptIQ_Technical_Report.docx)
- [Technical report PDF](ReceiptIQ_Technical_Report.pdf)
- [User manual PDF](ReceiptIQ_User_Manual.pdf)
- [Report Markdown source](report-source.md)
- [User manual source](../USER_GUIDE.md)

Rebuild the diagrams with uv run --locked python -m scripts.render_documentation_diagrams. From the project root, run scripts/build_documentation.py with a Windows Python environment providing python-docx, ReportLab and Pillow. The local build used the available bundled authoring environment and Windows Times New Roman. Report source page breaks control the PDF layout. The Word file uses editable headings, paragraphs, tables and images, internal chapter links and a page number field.

The title page uses verified student and project information. University, instructor, course code, semester and submission date were unavailable. The guides, diagrams, measured results and screenshots are indexed in the [developer guide](../DEVELOPER_GUIDE.md).

The technical PDF has 33 A4 pages and the user manual has three. Both PDFs were rendered and visually reviewed. The Word file was reopened and checked for its editable contents, embedded figures, internal links and page-number field. Separate Word pagination could not be rendered because the bundled document renderer did not have LibreOffice available.

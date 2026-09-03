from engineering_copilot.documents.chunking import chunk_pages
from engineering_copilot.documents.extractors import classify_document, extract


def test_chunk_pages_keeps_page_numbers():
    pages = [(1, "Introduction\n\n" + ("word " * 200)), (2, "REQUIREMENTS\n\nThe seat shall withstand 5000 psi.")]
    chunks = chunk_pages(pages, target_tokens=80, overlap_tokens=10)
    assert chunks
    assert any(c.page_number == 2 for c in chunks)


def test_extract_txt_and_classify():
    data = b"ECO-492 Engineering Change Order\nThe seat material shall change from Stellite to 316SS."
    result = extract(data, "text/plain", "eco-492.txt")
    assert "ECO-492" in result.text
    assert classify_document(result.text, "eco-492.txt") in {"eco", "requirement"}

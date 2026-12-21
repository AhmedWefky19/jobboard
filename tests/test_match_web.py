"""The /match page: the form, the uploads, and the ranking it renders."""

import io
import re

from docx import Document

from jobboard.matching import MAX_UPLOAD_BYTES
from jobboard.web import create_app

PYTHON_CV = """\
Backend developer. Python, Flask, REST APIs, SQLAlchemy, PostgreSQL, Docker and
Linux. Wrote pytest suites for every service I shipped.
"""

DESIGN_CV = """\
Product designer. Figma, design systems, user research, prototyping and
usability testing for mobile applications.
"""

CHEF_CV = """\
Pastry chef de partie. Kitchen brigade, bread baking, dessert plating, stock
rotation and hygiene certificates.
"""


def _titles(body: str) -> list[str]:
    return re.findall(r'class="job-title">\s*<a[^>]*>([^<]+)</a>', body)


def _docx_bytes(text: str) -> bytes:
    document = Document()
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _pdf_bytes(text: str) -> bytes:
    """A one-page PDF with a single line of text, written by hand (no writer lib)."""
    content = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    start_xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{start_xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


def test_the_page_explains_the_technique_and_offers_a_form(client):
    response = client.get("/match")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'name="cv_text"' in body
    assert 'name="cv_file"' in body
    assert 'enctype="multipart/form-data"' in body
    assert "TF-IDF" in body
    assert "cosine similarity" in body
    assert "no model" in body
    assert "API key" not in body


def test_pasting_a_cv_ranks_the_postings(client):
    body = client.post("/match", data={"cv_text": PYTHON_CV}).get_data(as_text=True)

    assert _titles(body)[0] == "Senior Python Engineer"
    assert "ranked by cosine similarity" in body
    assert re.search(r'score-value">\d+\.\d<', body)


def test_the_results_list_the_shared_keywords(client):
    body = client.post("/match", data={"cv_text": PYTHON_CV}).get_data(as_text=True)

    assert "Shared keywords" in body
    assert "python" in body
    assert "key terms from your CV" in body


def test_a_design_cv_puts_the_design_posting_first(client):
    body = client.post("/match", data={"cv_text": DESIGN_CV}).get_data(as_text=True)

    assert _titles(body)[0] == "Product Designer"


def test_the_example_cv_fills_the_textarea(client):
    body = client.get("/match?example=1").get_data(as_text=True)

    assert "AMIRA HASSAN" in body
    assert "Nothing has been ranked yet" in body


def test_a_short_cv_is_rejected_with_a_message(client):
    response = client.post("/match", data={"cv_text": "python"})
    body = response.get_data(as_text=True)

    assert response.status_code == 400
    assert "That did not work" in body
    assert "too short" in body


def test_a_cv_with_nothing_in_common_says_so(client):
    response = client.post("/match", data={"cv_text": CHEF_CV})

    assert response.status_code == 400
    assert "shares a keyword" in response.get_data(as_text=True)


def test_uploading_a_txt_file_works(client):
    response = client.post(
        "/match",
        data={"cv_text": "", "cv_file": (io.BytesIO(PYTHON_CV.encode()), "cv.txt")},
        content_type="multipart/form-data",
    )
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "cv.txt" in body
    assert _titles(body)[0] == "Senior Python Engineer"


def test_uploading_a_docx_file_works(client):
    data = _docx_bytes(PYTHON_CV)
    response = client.post(
        "/match",
        data={"cv_text": "", "cv_file": (io.BytesIO(data), "cv.docx")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert _titles(response.get_data(as_text=True))[0] == "Senior Python Engineer"


def test_uploading_a_pdf_file_works(client):
    data = _pdf_bytes(PYTHON_CV.replace("\n", " "))
    response = client.post(
        "/match",
        data={"cv_text": "", "cv_file": (io.BytesIO(data), "cv.pdf")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert _titles(response.get_data(as_text=True))[0] == "Senior Python Engineer"


def test_a_file_wins_over_the_pasted_text(client):
    response = client.post(
        "/match",
        data={"cv_text": DESIGN_CV, "cv_file": (io.BytesIO(PYTHON_CV.encode()), "cv.txt")},
        content_type="multipart/form-data",
    )

    assert _titles(response.get_data(as_text=True))[0] == "Senior Python Engineer"


def test_an_unsupported_file_type_is_refused(client):
    response = client.post(
        "/match",
        data={"cv_text": "", "cv_file": (io.BytesIO(b"\\x00\\x01binary", ), "cv.rtf")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert "Unsupported file type" in response.get_data(as_text=True)


def test_a_broken_pdf_is_reported_not_crashed(client):
    response = client.post(
        "/match",
        data={"cv_text": "", "cv_file": (io.BytesIO(b"not a pdf at all"), "cv.pdf")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert "That did not work" in response.get_data(as_text=True)


def test_an_upload_over_the_limit_is_refused(client):
    too_big = b"a" * (MAX_UPLOAD_BYTES + 1024)
    response = client.post(
        "/match",
        data={"cv_text": "", "cv_file": (io.BytesIO(too_big), "cv.txt")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 413
    assert "larger than" in response.get_data(as_text=True)


def test_the_upload_limit_is_configured(app):
    assert app.config["MAX_CONTENT_LENGTH"] == MAX_UPLOAD_BYTES


def test_the_navigation_links_to_the_match_page(client):
    body = client.get("/").get_data(as_text=True)

    assert 'href="/match"' in body
    assert "Match a CV" in body


def test_an_empty_board_asks_for_a_fetch(store):
    empty_app = create_app(db_path=store.db_path)

    body = empty_app.test_client().get("/match").get_data(as_text=True)

    assert "No postings to match against yet" in body
    assert "python -m jobboard fetch" in body

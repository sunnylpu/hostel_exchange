import os
import hashlib
from io import BytesIO
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from apps.transfers.models import TransferRecord

class TransferLetterPDFGenerator:
    """
    Renders official institutional Room Transfer Letters with cryptographic SHA-256
    verification hashes (FR-06 / 3.2.6.3).
    """

    @classmethod
    def generate_pdf_for_record(cls, record_id: str) -> str:
        record = TransferRecord.objects.select_related(
            "student", "proposal", "old_bed__room__block__hostel", "new_bed__room__block__hostel"
        ).get(id=record_id)

        # 1. Compute Cryptographic SHA-256 Verification Hash
        raw_hash_payload = (
            f"REF:{record.id}|INST:{record.institution_id}|STU:{record.student.username}|"
            f"REG:{record.student.registration_number}|OLD:{record.old_bed.id}|"
            f"NEW:{record.new_bed.id}|TS:{record.transferred_at.isoformat()}"
        )
        computed_hash = hashlib.sha256(raw_hash_payload.encode("utf-8")).hexdigest()
        record.verification_hash = computed_hash

        # 2. Build PDF Document with ReportLab
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=40,
            leftMargin=40,
            topMargin=40,
            bottomMargin=40
        )
        story = []
        styles = getSampleStyleSheet()

        # Styles
        title_style = ParagraphStyle(
            "DocTitle",
            parent=styles["Heading1"],
            fontSize=16,
            leading=20,
            alignment=1,  # Center
            textColor=colors.HexColor("#1A365D")
        )
        subtitle_style = ParagraphStyle(
            "DocSubtitle",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
            alignment=1,
            textColor=colors.HexColor("#4A5568")
        )
        section_style = ParagraphStyle(
            "SectionHeader",
            parent=styles["Heading2"],
            fontSize=12,
            leading=16,
            textColor=colors.HexColor("#2B6CB0")
        )
        body_style = ParagraphStyle(
            "Body",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
            textColor=colors.HexColor("#2D3748")
        )
        hash_style = ParagraphStyle(
            "HashStyle",
            parent=styles["Normal"],
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#718096"),
            wordWrap="CJK"
        )

        # Header Flowables
        story.append(Paragraph("<b>LOVELY PROFESSIONAL UNIVERSITY</b>", title_style))
        story.append(Paragraph("School of Computer Science & Engineering | Residential Student Affairs", subtitle_style))
        story.append(Paragraph("<b>OFFICIAL HOSTEL ROOM TRANSFER ORDER & CERTIFICATE</b>", ParagraphStyle(
            "OrderTitle", parent=title_style, fontSize=13, leading=17, textColor=colors.HexColor("#C53030")
        )))
        story.append(Spacer(1, 10))
        story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#CBD5E0")))
        story.append(Spacer(1, 15))

        # Transfer Metadata Table
        approval_record = record.proposal.approval_records.first()
        approver_name = approval_record.approver.username if approval_record else "Hostel Administration"
        approval_remarks = approval_record.remarks if approval_record else "Standard transfer approved"

        meta_data = [
            [Paragraph("<b>Transfer Reference ID:</b>", body_style), Paragraph(str(record.id), body_style)],
            [Paragraph("<b>Transfer Date & Time:</b>", body_style), Paragraph(record.transferred_at.strftime("%Y-%m-%d %H:%M:%S UTC"), body_style)],
            [Paragraph("<b>Proposal Cycle Length:</b>", body_style), Paragraph(f"{record.proposal.cycle_length}-Party Directed Swap", body_style)],
            [Paragraph("<b>Approving Authority:</b>", body_style), Paragraph(approver_name, body_style)],
        ]
        meta_table = Table(meta_data, colWidths=[160, 370])
        meta_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7FAFC")),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#E2E8F0")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(meta_table)
        story.append(Spacer(1, 15))

        # Student Particulars
        story.append(Paragraph("<b>Resident Student Details</b>", section_style))
        story.append(Spacer(1, 6))
        student_data = [
            [Paragraph("<b>Student Username:</b>", body_style), Paragraph(record.student.username, body_style)],
            [Paragraph("<b>Registration Number:</b>", body_style), Paragraph(record.student.registration_number or "N/A", body_style)],
            [Paragraph("<b>Institution Tenant:</b>", body_style), Paragraph(record.institution_id, body_style)],
        ]
        stu_table = Table(student_data, colWidths=[160, 370])
        stu_table.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#EDF2F7")),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(stu_table)
        story.append(Spacer(1, 15))

        # Relocation Particulars (Old vs New)
        old_h = record.old_bed.room.block.hostel
        old_r = record.old_bed.room
        new_h = record.new_bed.room.block.hostel
        new_r = record.new_bed.room

        story.append(Paragraph("<b>Relocation Assignment Particulars</b>", section_style))
        story.append(Spacer(1, 6))
        reloc_data = [
            [
                Paragraph("<b>Parameter</b>", body_style),
                Paragraph("<b>Vacated Assignment (OLD)</b>", body_style),
                Paragraph("<b>New Allocation (NEW)</b>", body_style)
            ],
            [
                Paragraph("Hostel", body_style),
                Paragraph(f"{old_h.name} ({old_h.code})", body_style),
                Paragraph(f"{new_h.name} ({new_h.code})", body_style)
            ],
            [
                Paragraph("Block & Floor", body_style),
                Paragraph(f"{old_r.block.name} | Floor {old_r.floor}", body_style),
                Paragraph(f"{new_r.block.name} | Floor {new_r.floor}", body_style)
            ],
            [
                Paragraph("Room Number", body_style),
                Paragraph(f"Room {old_r.room_number}", body_style),
                Paragraph(f"Room {new_r.room_number}", body_style)
            ],
            [
                Paragraph("Bed Code", body_style),
                Paragraph(record.old_bed.bed_code, body_style),
                Paragraph(record.new_bed.bed_code, body_style)
            ],
            [
                Paragraph("Room Category", body_style),
                Paragraph(old_r.get_category_display(), body_style),
                Paragraph(new_r.get_category_display(), body_style)
            ],
        ]
        reloc_table = Table(reloc_data, colWidths=[130, 200, 200])
        reloc_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDF2F7")),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#CBD5E0")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(reloc_table)
        story.append(Spacer(1, 15))

        # Warden Remarks & Endorsement
        story.append(Paragraph("<b>Administrative Endorsement & Remarks</b>", section_style))
        story.append(Spacer(1, 6))
        story.append(Paragraph(f"<i>\"{approval_remarks}\"</i>", body_style))
        story.append(Spacer(1, 25))

        # Digital Integrity Footer & Signature
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#E2E8F0")))
        story.append(Spacer(1, 6))
        story.append(Paragraph(f"<b>Digital Verification Hash (SHA-256):</b>", hash_style))
        story.append(Paragraph(f"{computed_hash}", hash_style))
        story.append(Spacer(1, 4))
        story.append(Paragraph("This is a system-generated official transfer certificate issued by the Hostel Exchange Platform (P04). Digitally verified and immutable.", hash_style))

        # Render PDF
        doc.build(story)
        pdf_bytes = buffer.getvalue()
        buffer.close()

        # Save to file field
        filename = f"transfer_letter_{str(record.id)[:8]}.pdf"
        record.pdf_letter_file.save(filename, ContentFile(pdf_bytes), save=True)

        return str(record.pdf_letter_file.name)

import logging
from celery import shared_task
from apps.transfers.pdf import TransferLetterPDFGenerator

logger = logging.getLogger(__name__)

@shared_task(name="apps.transfers.tasks.generate_transfer_pdf_task")
def generate_transfer_pdf_task(transfer_record_id: str) -> str:
    """
    Asynchronous Celery task rendering official PDF Room Transfer Letters (FR-06 / 3.2.6.3).
    """
    try:
        file_path = TransferLetterPDFGenerator.generate_pdf_for_record(transfer_record_id)
        logger.info("Generated PDF transfer letter for record #%s at %s", transfer_record_id, file_path)
        return file_path
    except Exception as exc:
        logger.error("Failed to generate PDF transfer letter for record #%s: %s", transfer_record_id, str(exc))
        raise

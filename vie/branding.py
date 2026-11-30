"""Approved document logo, without changing spreadsheet cells or calculations."""

from pathlib import Path

import pandas as pd
from openpyxl.drawing.image import Image
from openpyxl.utils import get_column_letter


LOGO_PATH = Path(__file__).resolve().parents[1] / "assets/images/logo_pdf.png"


def brand_sheet(sheet):
    logo = Image(str(LOGO_PATH))
    logo.height = 96 * logo.height / logo.width
    logo.width = 96
    sheet.add_image(logo, f"{get_column_letter(sheet.max_column+2)}1")


def write_branded_excel(frame, destination):
    with pd.ExcelWriter(destination, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False)
        brand_sheet(writer.sheets["Sheet1"])

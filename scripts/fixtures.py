"""Create public evaluation inputs with entirely fictional data."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def font(size):
    for filename in (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(filename).is_file():
            return ImageFont.truetype(filename, size)
    return ImageFont.load_default(size=size)


LEASE_FIELDS = {
    "landlord": "Avery Reed",
    "tenant": "Morgan Blake",
    "property_address": "14 Cedar Lane",
    "lease_start": "2027-04-01",
    "lease_end": "2028-03-31",
}

SPECIMEN_FIELDS = {
    "name": "Avery Reed",
    "id_number": "T123456789",
    "date_of_birth": "12-04-1998",
    "date_of_issue": "05-06-2024",
    "expiry_date": "04-06-2034",
}


def draw_fixture(directory, name, heading, lines, *, size=(1140, 1360)):
    image = Image.new("RGB", size, "#eeeee8")
    draw = ImageDraw.Draw(image)
    draw.rectangle((34, 34, size[0] - 34, size[1] - 34), fill="white", outline="black", width=4)
    draw.text((105, 105), heading, fill="black", font=font(50))
    for index, line in enumerate(lines):
        draw.text((105, 250 + index * 105), line, fill="#161b1c", font=font(37))
    image.save(directory / name)
    return directory / name


def fixtures(directory):
    directory.mkdir(exist_ok=True, parents=True)
    lines = [
        "Landlord: Avery Reed", "Tenant: Morgan Blake",
        "Property address: 14 Cedar Lane", "Lease start: 2027-04-01",
    ]
    valid = draw_fixture(directory, "rental-valid.png", "RENTAL AGREEMENT",
                         [*lines, "Lease end: 2028-03-31", "Fictional evaluation sample"])
    invalid = draw_fixture(directory, "rental-invalid.png", "RENTAL AGREEMENT",
                           [*lines, "Lease end: 2026-03-31", "Fictional evaluation sample"])
    unsupported = draw_fixture(directory, "unsupported.png", "INVENTORY LIST",
                               ["Parcel A", "Parcel B", "Fictional evaluation sample"])
    specimen = draw_fixture(directory, "specimen-id.png", "SPECIMEN IDENTITY CARD", [
        "Surname: REED", "Given name: AVERY", "Personal number: T123456789",
        "Date of birth: 12-04-1998", "Date of issue: 05-06-2024",
        "Date of expiry: 04-06-2034", "Sample for software demonstration",
    ], size=(1140, 1070))
    return valid, invalid, unsupported, specimen


if __name__ == "__main__":
    from argparse import ArgumentParser

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    fixtures(args.output)

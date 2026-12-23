"""Download the dataset from Kaggle to data/hillstrom.csv.

No account or API key needed. Stops if the file is not the expected one.
"""

import hashlib
import io
import zipfile
from urllib.request import urlopen

from src.analysis import EXPECTED_SHA256, ROOT

URL = "https://www.kaggle.com/api/v1/datasets/download/bofulee/kevin-hillstrom-minethatdata-e-mailanalytics"


def main():
    with urlopen(URL, timeout=120) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    names = [n for n in archive.namelist() if n.endswith(".csv")]
    if len(names) != 1:
        raise ValueError("Unexpected archive contents")
    content = archive.read(names[0])
    if hashlib.sha256(content).hexdigest() != EXPECTED_SHA256:
        raise ValueError("The dataset has changed")
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data" / "hillstrom.csv").write_bytes(content)


if __name__ == "__main__":
    main()

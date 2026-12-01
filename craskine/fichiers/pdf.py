"""Importation d'un schéma cinématique fourni en PDF : une page rendue en image.

CRASKINE 1.1 chargeait pdf.js depuis Internet au premier usage ; CRASKINE 2
rend le PDF localement avec PDFium (bibliothèque ``pypdfium2``), sans
connexion. La page est rendue assez finement pour être retracée (2 000 pixels
sur son plus grand côté par défaut).
"""

from __future__ import annotations

from typing import Tuple

import numpy as np

COTE_RENDU = 2000


def nombre_de_pages(chemin: str) -> int:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(chemin)
    try:
        return len(document)
    finally:
        document.close()


def rendre_page(chemin: str, page: int = 0, cote: int = COTE_RENDU) -> np.ndarray:
    """Image RVB (hauteur × largeur × 3, octets) de la page ``page`` (0 = première).

    Lève ``ValueError`` si le fichier n'est pas un PDF lisible ou si la page
    n'existe pas, ``ImportError`` si PDFium est absent.
    """
    import pypdfium2 as pdfium

    try:
        document = pdfium.PdfDocument(chemin)
    except pdfium.PdfiumError as exc:
        raise ValueError(f"PDF illisible : {exc}") from exc
    try:
        if not 0 <= page < len(document):
            raise ValueError(f"page {page + 1} absente (le document en compte {len(document)})")
        feuille = document[page]
        largeur, hauteur = feuille.get_size()
        echelle = cote / max(largeur, hauteur, 1.0)
        image = feuille.render(scale=echelle).to_numpy()
    finally:
        document.close()
    if image.ndim == 2:
        image = np.repeat(image[:, :, None], 3, axis=2)
    # PDFium rend en BGR(A) : on remet les canaux dans l'ordre RVB
    return np.ascontiguousarray(image[:, :, 2::-1][:, :, :3])


def taille(image: np.ndarray) -> Tuple[int, int]:
    return int(image.shape[1]), int(image.shape[0])

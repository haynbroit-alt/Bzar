#!/usr/bin/env python3
"""Prototype exploratoire de comparaison locale entre une référence bonne et une pièce.

Ce script n'est pas un contrôleur qualité : seuils et score doivent être calibrés
sur des séries de bonnes pièces et validés avec des défauts représentatifs.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image

MAX_IMAGE_FILE_BYTES = 100 * 1024 * 1024
MAX_IMAGE_PIXELS = 50_000_000


def validate_gray_u8(image: np.ndarray, name: str) -> None:
    if not isinstance(image, np.ndarray) or image.ndim != 2:
        raise ValueError(f"{name} doit être une image mono-canal.")
    if image.dtype != np.uint8:
        raise ValueError(f"{name} doit être normalisée explicitement en uint8.")
    if image.size == 0:
        raise ValueError(f"{name} ne contient aucun pixel.")


def read_gray(path: Path) -> np.ndarray:
    try:
        if Path(path).stat().st_size > MAX_IMAGE_FILE_BYTES:
            raise ValueError("Le fichier image dépasse la taille locale maximale autorisée.")
        with Image.open(path) as metadata:
            width, height = metadata.size
    except OSError as exc:
        raise ValueError("Image absente ou inaccessible.") from exc
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError("Les dimensions de l'image dépassent la limite locale autorisée.") from exc
    if width < 1 or height < 1 or width * height > MAX_IMAGE_PIXELS:
        raise ValueError("L'image dépasse le nombre de pixels maximal du pilote local.")
    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if image is None:
        raise ValueError("Image illisible ou format non pris en charge.")
    if image.dtype != np.uint8:
        raise ValueError("Seules les images 8 bits sont prises en charge; aucune normalisation implicite.")
    if image.ndim == 2:
        gray = image
    elif image.ndim == 3 and image.shape[2] == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    elif image.ndim == 3 and image.shape[2] == 4:
        gray = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    else:
        raise ValueError("L'image doit être en niveaux de gris, BGR ou BGRA.")
    validate_gray_u8(gray, "image")
    if gray.size > MAX_IMAGE_PIXELS:
        raise ValueError("L'image dépasse le nombre de pixels maximal du pilote local.")
    return np.ascontiguousarray(gray)


def robust_exposure_match(reference: np.ndarray, inspection: np.ndarray,
                          valid_mask: np.ndarray | None = None) -> np.ndarray:
    """Match l'exposition globale par percentiles; ne corrige pas les lumières locales."""
    validate_gray_u8(reference, "reference")
    validate_gray_u8(inspection, "inspection")
    if reference.shape != inspection.shape:
        raise ValueError("Les deux images doivent avoir les mêmes dimensions")
    ref = reference.astype(np.float32)
    ins = inspection.astype(np.float32)
    if valid_mask is None:
        valid = np.ones(reference.shape, dtype=bool)
    else:
        if not isinstance(valid_mask, np.ndarray) or valid_mask.shape != reference.shape:
            raise ValueError("Le masque de validité doit avoir la même forme que les images")
        valid = valid_mask > 0
    if not np.any(valid):
        raise ValueError("Aucun pixel valide pour normaliser l'exposition")
    ref_lo, ref_hi = np.percentile(ref[valid], [2, 98])
    ins_lo, ins_hi = np.percentile(ins[valid], [2, 98])
    if ref_hi - ref_lo < 1e-3 or ins_hi - ins_lo < 1e-3:
        raise ValueError("Contraste insuffisant pour normaliser les images")
    matched = (ins - ins_lo) * ((ref_hi - ref_lo) / (ins_hi - ins_lo)) + ref_lo
    return np.clip(matched, 0, 255).astype(np.uint8)


def gradient_magnitude(image: np.ndarray) -> np.ndarray:
    """Retourne la force locale des contours, comme indice descriptif seulement."""
    image_f = image.astype(np.float32)
    grad_x = cv2.Sobel(image_f, cv2.CV_32F, 1, 0, ksize=3)
    grad_y = cv2.Sobel(image_f, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.magnitude(grad_x, grad_y)


def describe_component(component_mask: np.ndarray, residual: np.ndarray,
                       edge_change: np.ndarray) -> dict:
    """Décrit la géométrie et les indices d'une zone, sans nommer un défaut."""
    ys, xs = np.nonzero(component_mask)
    if xs.size == 0:
        raise ValueError("Impossible de décrire une composante vide")

    width = int(xs.max() - xs.min() + 1)
    height = int(ys.max() - ys.min() + 1)
    bbox_aspect = float(max(width, height) / max(1, min(width, height)))
    if xs.size >= 2:
        points = np.column_stack((xs, ys)).astype(np.float64)
        covariance = np.cov(points, rowvar=False, bias=True)
        eigenvalues, eigenvectors = np.linalg.eigh(covariance)
        major = max(float(eigenvalues[-1]), 0.0)
        minor = max(float(eigenvalues[0]), 0.0)
        elongation = float(np.sqrt((major + 1e-6) / (minor + 1e-6)))
        axis = eigenvectors[:, -1]
        orientation_deg = float(np.degrees(np.arctan2(axis[1], axis[0])) % 180.0)
    else:
        elongation = 1.0
        orientation_deg = None

    if bbox_aspect >= 2.2 and elongation >= 2.0:
        shape_hint = "line_like"
        review_hint = (
            "Écart allongé : vérifier s’il correspond à une marque linéaire; "
            "ce n’est pas un diagnostic de rayure."
        )
    elif bbox_aspect <= 1.5 and elongation <= 1.8:
        shape_hint = "compact"
        review_hint = "Écart compact : vérifier une marque localisée, un reflet ou une salissure."
    else:
        shape_hint = "irregular"
        review_hint = "Écart irrégulier : examiner la texture, les bords et la prise de vue."

    local_residual = residual[component_mask].astype(np.float32)
    local_edge_change = edge_change[component_mask].astype(np.float32)
    return {
        "shape_hint": shape_hint,
        "review_hint": review_hint,
        "bbox_aspect_ratio": round(bbox_aspect, 3),
        "elongation_ratio": round(elongation, 3),
        "orientation_deg": round(orientation_deg, 1) if orientation_deg is not None else None,
        "mean_abs_difference_levels": round(float(np.mean(local_residual)), 2),
        "p95_abs_difference_levels": round(float(np.percentile(local_residual, 95)), 2),
        "p95_edge_change": round(float(np.percentile(local_edge_change, 95)), 2),
    }


def compare(reference: np.ndarray, inspection: np.ndarray, *, score_threshold: float,
            min_registration_correlation: float, min_area_px: int,
            min_valid_coverage: float,
            max_translation_px: float,
            max_linear_deviation: float) -> tuple[dict, np.ndarray, np.ndarray, np.ndarray]:
    validate_gray_u8(reference, "reference")
    validate_gray_u8(inspection, "inspection")
    if reference.shape != inspection.shape:
        raise ValueError("Les deux images doivent avoir les mêmes dimensions")
    if (isinstance(min_valid_coverage, bool) or not isinstance(min_valid_coverage, (int, float))
            or not np.isfinite(min_valid_coverage) or not 0 <= min_valid_coverage <= 1):
        raise ValueError("min_valid_coverage doit être dans [0, 1]")
    for name, value in (("max_translation_px", max_translation_px),
                        ("max_linear_deviation", max_linear_deviation)):
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not np.isfinite(value) or value < 0):
            raise ValueError(f"{name} doit être un nombre fini positif ou nul.")
    if not 0 < min_registration_correlation <= 1:
        raise ValueError("min_registration_correlation doit être dans ]0, 1]")
    if not 0 < score_threshold <= 255:
        raise ValueError("score_threshold doit être dans ]0, 255]")
    if not 1 <= min_area_px:
        raise ValueError("min_area_px doit être positif")

    h, w = reference.shape
    ref_f = reference.astype(np.float32) / 255.0
    ins_f = inspection.astype(np.float32) / 255.0
    warp = np.eye(2, 3, dtype=np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6)
    try:
        correlation, warp = cv2.findTransformECC(
            ref_f, ins_f, warp, cv2.MOTION_AFFINE, criteria,
            inputMask=None, gaussFiltSize=5,
        )
    except cv2.error as exc:
        result = {
            "status": "ABSTAIN_REGISTRATION_FAILED",
            "reason": "L'alignement affine n'a pas convergé.",
            "registration_correlation": None,
            "candidate_count": 0,
            "largest_area_px": 0,
        }
        return result, inspection, np.zeros_like(reference), np.zeros_like(reference)

    aligned = cv2.warpAffine(
        inspection, warp, (w, h),
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_CONSTANT, borderValue=0,
    )
    valid = cv2.warpAffine(
        np.full((h, w), 255, dtype=np.uint8), warp, (w, h),
        flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_CONSTANT, borderValue=0,
    )
    # Ignore the resampling rim: it can otherwise look like a defect.
    valid[:3, :] = 0
    valid[-3:, :] = 0
    valid[:, :3] = 0
    valid[:, -3:] = 0

    valid_coverage = float(np.count_nonzero(valid) / valid.size)
    if not np.isfinite(warp).all() or not np.isfinite(correlation):
        result = {
            "status": "ABSTAIN_ALIGNMENT_IMPLAUSIBLE",
            "reason": "La transformation estimée contient une valeur non finie.",
            "registration_correlation": None,
            "valid_coverage_fraction": valid_coverage,
            "warp_affine": None,
            "candidate_count": 0,
            "largest_area_px": 0,
        }
        return result, aligned, np.zeros_like(reference), valid
    warp_affine = [[float(value) for value in row] for row in warp]
    translation_norm = float(np.hypot(warp[0, 2], warp[1, 2]))
    linear_deviation = float(np.linalg.norm(warp[:, :2] - np.eye(2), ord="fro"))

    if float(correlation) < min_registration_correlation:
        result = {
            "status": "ABSTAIN_REGISTRATION_LOW",
            "reason": "La corrélation d'alignement est sous le minimum configuré.",
            "registration_correlation": float(correlation),
            "valid_coverage_fraction": valid_coverage,
            "warp_affine": warp_affine,
            "candidate_count": 0,
            "largest_area_px": 0,
        }
        return result, aligned, np.zeros_like(reference), valid

    if valid_coverage <= 0 or valid_coverage < min_valid_coverage:
        result = {
            "status": "ABSTAIN_COVERAGE_LOW",
            "reason": "Le recouvrement valide est sous le minimum configuré.",
            "registration_correlation": float(correlation),
            "valid_coverage_fraction": valid_coverage,
            "min_valid_coverage": float(min_valid_coverage),
            "warp_affine": warp_affine,
            "candidate_count": 0,
            "largest_area_px": 0,
        }
        return result, aligned, np.zeros_like(reference), valid

    if ((max_translation_px is not None and translation_norm > max_translation_px)
            or (max_linear_deviation is not None and linear_deviation > max_linear_deviation)):
        result = {
            "status": "ABSTAIN_ALIGNMENT_IMPLAUSIBLE",
            "reason": "La transformation dépasse une limite de plausibilité configurée.",
            "registration_correlation": float(correlation),
            "valid_coverage_fraction": valid_coverage,
            "warp_affine": warp_affine,
            "translation_norm_px": translation_norm,
            "linear_deviation_frobenius": linear_deviation,
            "max_translation_px": max_translation_px,
            "max_linear_deviation": max_linear_deviation,
            "candidate_count": 0,
            "largest_area_px": 0,
        }
        return result, aligned, np.zeros_like(reference), valid

    matched = robust_exposure_match(reference, aligned, valid)
    residual = cv2.absdiff(reference, matched)
    residual[valid == 0] = 0

    raw_mask = ((residual >= score_threshold) & (valid > 0)).astype(np.uint8) * 255
    kernel = np.ones((3, 3), dtype=np.uint8)
    mask = cv2.morphologyEx(raw_mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)

    components = []
    edge_change = np.abs(gradient_magnitude(reference) - gradient_magnitude(matched))
    edge_change[valid == 0] = 0
    for label in range(1, count):
        x, y, bw, bh, area = (int(v) for v in stats[label])
        if area >= min_area_px:
            components.append({
                "label": label,
                "x": x,
                "y": y,
                "width": bw,
                "height": bh,
                "area_px": area,
                "centroid_x": float(centroids[label][0]),
                "centroid_y": float(centroids[label][1]),
                "detail_reading": describe_component(labels == label, residual, edge_change),
            })
    components.sort(key=lambda item: (-item["area_px"], item["y"], item["x"]))
    p95 = float(np.percentile(residual[valid > 0], 95)) if np.any(valid > 0) else None
    result = {
        "status": "CANDIDATE_ANOMALY" if components else "ABSTAIN_NO_CANDIDATE",
        "reason": (
            "Écart local au-dessus du seuil; revue visuelle nécessaire."
            if components else
            "Aucun écart n'a franchi le seuil dans les pixels valides; cela n'établit pas l'absence de défaut."
        ),
        "registration_correlation": float(correlation),
        "valid_coverage_fraction": valid_coverage,
        "warp_affine": warp_affine,
        "translation_norm_px": translation_norm,
        "linear_deviation_frobenius": linear_deviation,
        "residual_p95": p95,
        "score_threshold": float(score_threshold),
        "candidate_count": len(components),
        "largest_area_px": components[0]["area_px"] if components else 0,
        "candidates": components,
        "coordinate_frame": "image de référence, après alignement affine de l'image inspectée",
    }
    return result, aligned, residual, mask


def save_candidate_detail_panels(result: dict, reference: np.ndarray, aligned: np.ndarray,
                                 residual: np.ndarray, out_dir: Path) -> None:
    """Sauvegarde une vue rapprochée de chaque candidat, côte à côte avec la référence."""
    image_h, image_w = reference.shape
    for rank, candidate in enumerate(result.get("candidates", []), start=1):
        x, y = int(candidate["x"]), int(candidate["y"])
        box_w, box_h = int(candidate["width"]), int(candidate["height"])
        padding = max(12, min(48, max(box_w, box_h) // 2))
        x0, y0 = max(0, x - padding), max(0, y - padding)
        x1, y1 = min(image_w, x + box_w + padding), min(image_h, y + box_h + padding)
        box = (x - x0, y - y0, x - x0 + box_w - 1, y - y0 + box_h - 1)

        panels = []
        for image, label in (
            (reference, "Reference"),
            (aligned, "Inspection alignee"),
            (residual, "Ecart"),
        ):
            crop = cv2.cvtColor(image[y0:y1, x0:x1], cv2.COLOR_GRAY2BGR)
            cv2.rectangle(crop, (box[0], box[1]), (box[2], box[3]), (0, 0, 255), 1)
            title = np.zeros((24, crop.shape[1], 3), dtype=np.uint8)
            cv2.putText(title, label, (5, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                        (235, 235, 235), 1, cv2.LINE_AA)
            panels.append(np.vstack((title, crop)))

        panel_path = out_dir / f"detail_candidat_{rank:03d}.png"
        _write_image(panel_path, np.hstack(panels))


def _write_image(path: Path, image: np.ndarray) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, prefix=".oeil-", suffix=path.suffix, delete=False
        ) as stream:
            temporary = Path(stream.name)
        if not cv2.imwrite(str(temporary), image):
            raise OSError("Échec de l'écriture d'un artefact image.")
        os.replace(temporary, path)
    except (OSError, cv2.error):
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def _write_text_atomic(path: Path, text: str) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=".oeil-", suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except OSError:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def save_outputs(result: dict, reference: np.ndarray, aligned: np.ndarray,
                 residual: np.ndarray, mask: np.ndarray, out_dir: Path) -> None:
    if out_dir.is_symlink():
        raise OSError("Le dossier d'artefacts ne peut pas être un lien symbolique.")
    if out_dir.exists() and any(out_dir.iterdir()):
        raise OSError("Le dossier d'artefacts doit être neuf ou vide.")
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(out_dir, 0o700)
    _write_image(out_dir / "inspection_alignee.png", aligned)
    _write_image(out_dir / "ecart.png", residual)
    _write_image(out_dir / "masque_candidats.png", mask)

    overlay = cv2.cvtColor(aligned, cv2.COLOR_GRAY2BGR)
    if result.get("status") == "CANDIDATE_ANOMALY" and result.get("candidates"):
        c = result["candidates"][0]
        cx = int(round(c["centroid_x"]))
        cy = int(round(c["centroid_y"]))
        radius = max(12, int(np.ceil(np.hypot(c["width"], c["height"]) / 2)))
        cv2.circle(overlay, (cx, cy), radius, (0, 0, 255), 3)
    _write_image(out_dir / "resultat_entoure.png", overlay)
    save_candidate_detail_panels(result, reference, aligned, residual, out_dir)
    _write_text_atomic(
        out_dir / "resultat.json",
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path, help="Photo d'une pièce jugée bonne")
    parser.add_argument("--inspection", required=True, type=Path, help="Photo à examiner")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--score-threshold", required=True, type=float,
                        help="Seuil de différence en niveaux de gris (0-255), à calibrer")
    parser.add_argument("--min-registration-correlation", required=True, type=float,
                        help="Minimum ECC (0-1), à calibrer sur prises acceptables")
    parser.add_argument("--min-area-px", required=True, type=int,
                        help="Aire minimale d'un candidat en pixels, à calibrer")
    parser.add_argument("--min-valid-coverage", required=True, type=float,
                        help="Recouvrement valide minimal après recalage (0-1), à calibrer")
    parser.add_argument("--max-translation-px", required=True, type=float,
                        help="Translation maximale autorisée par l'alignement, à calibrer")
    parser.add_argument("--max-linear-deviation", required=True, type=float,
                        help="Écart linéaire affine maximal autorisé, à calibrer")
    args = parser.parse_args()

    try:
        reference = read_gray(args.reference)
        inspection = read_gray(args.inspection)
        result, aligned, residual, mask = compare(
            reference, inspection,
            score_threshold=args.score_threshold,
            min_registration_correlation=args.min_registration_correlation,
            min_area_px=args.min_area_px,
            min_valid_coverage=args.min_valid_coverage,
            max_translation_px=args.max_translation_px,
            max_linear_deviation=args.max_linear_deviation,
        )
        save_outputs(result, reference, aligned, residual, mask, args.output_dir)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError) as exc:
        print(f"Erreur d'entrée: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

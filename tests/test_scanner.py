import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scanner import find_page_corners, four_point_transform, main, order_points, process_image

SCANNER = Path(__file__).resolve().parents[1] / "scanner.py"


def make_doc_image(path, size=(800, 600), angle=12):
    """White tilted page on a dark background, with dark text lines."""
    img = np.full((size[1], size[0], 3), 40, dtype=np.uint8)
    center = (size[0] // 2, size[1] // 2)
    rect = (center, (520, 380), angle)
    box = cv2.boxPoints(rect).astype(np.int32)
    cv2.fillPoly(img, [box], (245, 245, 245))
    for i, y in enumerate(range(220, 420, 36)):
        cv2.line(img, (300, y), (500, y), (30, 30, 30), 3)
    cv2.imwrite(str(path), img)
    return path


def test_scans_tilted_document(tmp_path):
    src = make_doc_image(tmp_path / "photo.png")
    out = tmp_path / "scan.png"
    process_image(str(src), str(out))
    result = cv2.imread(str(out), cv2.IMREAD_GRAYSCALE)
    assert result is not None
    assert result.ndim == 2
    assert result.size > 0
    # Mostly paper: the scan is a light page, not a dark frame.
    assert (result > 200).mean() > 0.6


def test_no_threshold_keeps_grayscale_values(tmp_path):
    src = make_doc_image(tmp_path / "photo.png")
    out = tmp_path / "gray.png"
    process_image(str(src), str(out), apply_threshold=False)
    result = cv2.imread(str(out), cv2.IMREAD_GRAYSCALE)
    assert result is not None
    # Not binarized: there are mid-tone pixels between black and white.
    assert ((result > 20) & (result < 235)).mean() > 0.01


def test_missing_input_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        process_image(str(tmp_path / "nope.png"), str(tmp_path / "out.png"))


def test_blank_image_raises_value_error(tmp_path):
    blank = tmp_path / "blank.png"
    cv2.imwrite(str(blank), np.zeros((600, 800, 3), dtype=np.uint8))
    with pytest.raises(ValueError, match="contour"):
        process_image(str(blank), str(tmp_path / "out.png"))


def test_collinear_points_raise():
    pts = np.array([[0, 0], [10, 10], [20, 20], [30, 30]], dtype=np.float32)
    img = np.zeros((40, 40, 3), dtype=np.uint8)
    with pytest.raises(ValueError, match="collinear"):
        four_point_transform(img, pts)


def test_tiny_quad_is_not_a_page():
    edged = np.zeros((600, 800), dtype=np.uint8)
    cv2.rectangle(edged, (100, 100), (140, 130), 255, 2)
    assert find_page_corners(edged) is None


def test_warp_never_collapses_to_one_pixel():
    img = np.zeros((10, 10, 3), dtype=np.uint8)
    pts = np.array([[5, 5], [5.4, 5], [5.4, 5.4], [5, 5.4]], dtype=np.float32)
    warped = four_point_transform(img, pts)
    assert warped.shape[0] >= 2 and warped.shape[1] >= 2


def test_order_points_returns_corners_in_order():
    pts = np.array([[400, 50], [50, 300], [350, 320], [80, 40]], dtype=np.float32)
    ordered = order_points(pts)
    assert ordered[0].tolist() == [80, 40]   # top-left
    assert ordered[1].tolist() == [400, 50]  # top-right
    assert ordered[2].tolist() == [350, 320]  # bottom-right
    assert ordered[3].tolist() == [50, 300]  # bottom-left


def test_cli_missing_file_exits_1_with_stderr(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(SCANNER), "-i", str(tmp_path / "nope.png"),
         "-o", str(tmp_path / "out.png")],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 1
    assert "scanner:" in proc.stderr


def test_cli_scans_and_exits_0(tmp_path):
    src = make_doc_image(tmp_path / "photo.png")
    out = tmp_path / "scan.png"
    proc = subprocess.run(
        [sys.executable, str(SCANNER), "-i", str(src), "-o", str(out),
         "--canny-low", "50", "--canny-high", "150", "--block-size", "21"],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert out.exists()


def test_cli_rejects_even_block_size(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(SCANNER), "-i", "x.png", "-o", "y.png", "--block-size", "10"],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 2
    assert "block-size" in proc.stderr


def test_main_returns_1_on_bad_image(tmp_path):
    assert main(["-i", str(tmp_path / "nope.png"), "-o", str(tmp_path / "o.png")]) == 1

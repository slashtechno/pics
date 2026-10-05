"""The steganographic engine: each 4x4 tile of the Haar-transformed luminance carries one payload bit in
its largest singular value (every tile repeats the payload; a majority vote reads it back). Luminance
because JPEG halves chroma resolution. Behavior edits never go in this file; they go in `hub/share/hidden.py`.

The tile technique (dwtDctSvd) is derived from invisible-watermark, MIT License, Copyright (c) 2021 ShieldMnt;
the license text is in stegmath.LICENSE next to this file.
"""

import cv2
import numpy as np
from pywt import dwt2, idwt2

BLOCK = 4  # the DWT/DCT tile size, in DWT-approximation pixels (so 4 source pixels per side)
SCALE = 36  # quantization step on the tile's largest singular value; upstream default
MIN_PIXELS = 256 * 256  # the tile math needs at least this much image to work with


def _tiles(frame):
    num = 0
    for i in range(frame.shape[0] // BLOCK):
        for j in range(frame.shape[1] // BLOCK):
            yield num, frame[i * BLOCK : i * BLOCK + BLOCK, j * BLOCK : j * BLOCK + BLOCK]
            num += 1


def stamp(bgr_u8: np.ndarray, bits: list[int]) -> np.ndarray:
    """BGR uint8 in, marked BGR uint8 out. `bits` repeats across every tile of the Y channel."""
    row, col, _ = bgr_u8.shape
    if row * col < MIN_PIXELS:
        raise ValueError(f"the image is too small to hold a mark: {col}x{row}")
    # uint8 YUV, not float: cv2's float YUV lives in 0..1 and bin-sized steps would be nonsense there
    yuv = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2YUV)
    fr, fc = (row // 4) * 4, (col // 4) * 4
    ca, (h_det, v_det, d_det) = dwt2(yuv[:fr, :fc, 0], "haar")
    for num, b in _tiles(ca):
        # cv2.dct misreads non-contiguous slices' strides; copy the 4x4 tile
        fb = np.ascontiguousarray(b, dtype=np.float32)
        u, s, vt = np.linalg.svd(cv2.dct(fb))
        s[0] = (s[0] // SCALE + 0.25 + 0.5 * bits[num % len(bits)]) * SCALE
        b[:, :] = cv2.idct(u @ np.diag(s) @ vt)
    yuv[:fr, :fc, 0] = np.clip(idwt2((ca, (h_det, v_det, d_det)), "haar"), 0, 255)
    return cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR)


def read(bgr_u8: np.ndarray, bit_count: int) -> np.ndarray | None:
    """The mark's bits by majority vote over tiles, or None if the image is too small. `bgr_u8` must be
    the shape the mark was stamped at."""
    row, col, _ = bgr_u8.shape
    if row * col < MIN_PIXELS:
        return None
    yuv = cv2.cvtColor(bgr_u8, cv2.COLOR_BGR2YUV)
    ones = np.zeros(bit_count)
    votes = 0
    ca, _ = dwt2(yuv[: (row // 4) * 4, : (col // 4) * 4, 0], "haar")
    for num, b in _tiles(ca):
        fb = np.ascontiguousarray(b, dtype=np.float32)
        _, s, _ = np.linalg.svd(cv2.dct(fb))
        ones[num % bit_count] += (s[0] % SCALE) > 0.5 * SCALE
        votes += 1
    return (ones * 2 > votes / bit_count).astype(np.uint8)
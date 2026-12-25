"""Clean-room vectorized color-space distance maps (0..100 scale).

The formulas follow the mathematical definitions in the upstream architecture
study (Simba color distance units) and are implemented independently in NumPy.
No upstream source code is copied or executed. Inputs are BGR uint8 images in
OpenCV channel order; targets are RGB integers in 0..255.
"""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np

D65_XN = 0.95047
D65_YN = 1.00000
D65_ZN = 1.08883
MULTIPLIERS = Sequence[float]


def _multipliers(multipliers: Sequence[float] | None) -> tuple[float, float, float]:
    values = (1.0, 1.0, 1.0) if multipliers is None else tuple(float(v) for v in multipliers)
    if len(values) != 3:
        raise ValueError("multipliers must contain three channel weights")
    if not all(np.isfinite(v) and v >= 0 for v in values):
        raise ValueError("multipliers must be finite and non-negative")
    return values


def bgr_to_rgb(bgr: np.ndarray) -> np.ndarray:
    return np.asarray(bgr, dtype=np.float64)[..., ::-1]


def srgb_to_linear(rgb01: np.ndarray) -> np.ndarray:
    rgb = np.asarray(rgb01, dtype=np.float64)
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def rgb_to_hsv(rgb255: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rgb = np.asarray(rgb255, dtype=np.float64) / 255.0
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cmax = np.maximum(r, np.maximum(g, b))
    cmin = np.minimum(r, np.minimum(g, b))
    delta = cmax - cmin
    saturation = np.where(cmax > 0, delta / np.maximum(cmax, 1e-20), 0.0)
    hue = np.zeros_like(cmax)
    non_gray = delta > 0
    safe_delta = np.where(non_gray, delta, 1.0)
    r_max = non_gray & (r == cmax)
    g_max = non_gray & ~r_max & (g == cmax)
    b_max = non_gray & ~r_max & ~g_max
    hue = np.where(r_max, ((g - b) / safe_delta) % 6.0, hue)
    hue = np.where(g_max, (b - r) / safe_delta + 2.0, hue)
    hue = np.where(b_max, (r - g) / safe_delta + 4.0, hue)
    hue = np.where(non_gray, (hue * 60.0) % 360.0, 0.0)
    return hue, saturation * 100.0, cmax * 100.0


def rgb_to_hsl(rgb255: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rgb = np.asarray(rgb255, dtype=np.float64) / 255.0
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cmax = np.maximum(r, np.maximum(g, b))
    cmin = np.minimum(r, np.minimum(g, b))
    delta = cmax - cmin
    lightness = (cmax + cmin) * 0.5
    saturation = np.where(
        delta == 0,
        0.0,
        np.where(lightness < 0.5, delta / np.maximum(cmax + cmin, 1e-20),
                 delta / np.maximum(2.0 - cmax - cmin, 1e-20)),
    )
    hue = np.zeros_like(cmax)
    non_gray = delta > 0
    safe_delta = np.where(non_gray, delta, 1.0)
    r_max = non_gray & (r == cmax)
    g_max = non_gray & ~r_max & (g == cmax)
    b_max = non_gray & ~r_max & ~g_max
    hue = np.where(r_max, ((g - b) / safe_delta) * 60.0, hue)
    hue = np.where(g_max, (2.0 + (b - r) / safe_delta) * 60.0, hue)
    hue = np.where(b_max, (4.0 + (r - g) / safe_delta) * 60.0, hue)
    hue = np.where(hue < 0, hue + 360.0, hue)
    return hue, saturation * 100.0, lightness * 100.0


def _rgb_to_xyz_lab(rgb255: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    linear = srgb_to_linear(np.asarray(rgb255, dtype=np.float64) / 255.0)
    r, g, b = linear[..., 0], linear[..., 1], linear[..., 2]
    x = (r * 0.4124 + g * 0.3576 + b * 0.1805) / D65_XN
    y = (r * 0.2126 + g * 0.7152 + b * 0.0722) / D65_YN
    z = (r * 0.0193 + g * 0.1192 + b * 0.9505) / D65_ZN
    xyz = np.stack([x * 100.0, y * 100.0, z * 100.0], axis=-1)

    def f(value: np.ndarray) -> np.ndarray:
        return np.where(value > 0.008856, np.cbrt(value), 7.787 * value + 0.137931)

    fx, fy, fz = f(x), f(y), f(z)
    lab = np.stack([116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz)], axis=-1)
    return xyz, lab, x, y


def rgb_to_lab(rgb255: np.ndarray) -> np.ndarray:
    return _rgb_to_xyz_lab(rgb255)[1]


def rgb_to_lch(rgb255: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    lab = rgb_to_lab(rgb255)
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    hue = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360.0
    return lab[..., 0], chroma, hue


def _deltae_raw(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """Simba-style CIE94-like color difference before multiplicative weights."""
    l1, a1, b1 = lab1
    l2, a2, b2 = lab2
    c1 = np.hypot(a1, b1)
    c2 = np.hypot(a2, b2)
    dl = l2 - l1
    dc = c2 - c1
    de = np.sqrt(dl * dl + (a1 - a2) ** 2 + (b1 - b2) ** 2)
    dh_sq = de * de - dl * dl - dc * dc
    dh = np.where(np.sqrt(de) > np.sqrt(np.abs(dl)) + np.sqrt(np.abs(dc)),
                  np.sqrt(np.maximum(dh_sq, 0.0)), 0.0)
    sc = 1.0 + 0.045 * ((c1 + c2) * 0.5)
    sh = 1.0 + 0.015 * ((c1 + c2) * 0.5)
    return dl, dc / sc, dh / sh


def _deltae_max(multipliers: tuple[float, float, float]) -> float:
    lab1 = (np.array(0.0), np.array(-92.0), np.array(-113.0))
    lab2 = (np.array(100.0), np.array(92.0), np.array(92.0))
    dl, dc, dh = _deltae_raw(lab1, lab2)
    m0, m1, m2 = multipliers
    return float(np.sqrt((dl * m0) ** 2 + (dc * m1) ** 2 + (dh * m2) ** 2))


def distance_map(
    image_bgr: np.ndarray,
    target_rgb: Sequence[int],
    metric: str,
    multipliers: Sequence[float] | None = None,
) -> np.ndarray:
    """Return a per-pixel distance map in the normalized 0..100 scale."""
    image = np.asarray(image_bgr)
    if image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("image_bgr must have shape HxWx3")
    target = np.asarray(tuple(target_rgb), dtype=np.float64)
    if target.shape != (3,):
        raise ValueError("target_rgb must contain three RGB values")
    target = np.clip(target, 0, 255)
    m0, m1, m2 = _multipliers(multipliers)
    rgb_image = bgr_to_rgb(image)
    rgb_target = target.reshape(1, 1, 3)
    name = metric.lower()
    if name == "rgb":
        diff = (rgb_image - target) * np.array([m0, m1, m2])
        raw = np.sqrt(np.sum(diff * diff, axis=-1))
        maximum = np.sqrt((255.0 * m0) ** 2 + (255.0 * m1) ** 2 + (255.0 * m2) ** 2)
    elif name in {"hsv", "hsl"}:
        if name == "hsv":
            h_img, s_img, v_img = rgb_to_hsv(rgb_image)
            h_tgt, s_tgt, v_tgt = rgb_to_hsv(rgb_target)
            third_img, third_tgt = v_img, v_tgt
        else:
            h_img, s_img, v_img = rgb_to_hsl(rgb_image)
            h_tgt, s_tgt, v_tgt = rgb_to_hsl(rgb_target)
            third_img, third_tgt = v_img, v_tgt
        dh = np.abs(h_img - h_tgt)
        dh = np.where(dh >= 180.0, 360.0 - dh, dh)
        gray = (s_img < 1e-10) | (s_tgt < 1e-10)
        dh = np.where(gray, 0.0, dh * np.maximum(s_img, s_tgt) / 100.0)
        ds = s_img - s_tgt
        dthird = third_img - third_tgt
        raw = np.sqrt((dh * m0) ** 2 + (ds * m1) ** 2 + (dthird * m2) ** 2)
        maximum = np.sqrt((180.0 * m0) ** 2 + (100.0 * m1) ** 2 + (100.0 * m2) ** 2)
    elif name == "xyz":
        xyz_img = _rgb_to_xyz_lab(rgb_image)[0]
        xyz_tgt = _rgb_to_xyz_lab(rgb_target)[0]
        diff = (xyz_img - xyz_tgt) * np.array([m0, m1, m2])
        raw = np.sqrt(np.sum(diff * diff, axis=-1))
        maximum = 100.0 * np.sqrt(m0 * m0 + m1 * m1 + m2 * m2)
    elif name in {"lab", "deltae"}:
        lab_img = rgb_to_lab(rgb_image)
        lab_tgt = rgb_to_lab(rgb_target)
        if name == "lab":
            diff = (lab_img - lab_tgt) * np.array([m0, m1, m2])
            raw = np.sqrt(np.sum(diff * diff, axis=-1))
            maximum = np.sqrt((100.0 * m0) ** 2 + (200.0 * m1) ** 2 + (200.0 * m2) ** 2)
        else:
            dl, dc, dh = _deltae_raw(
                (lab_img[..., 0], lab_img[..., 1], lab_img[..., 2]),
                (lab_tgt[..., 0], lab_tgt[..., 1], lab_tgt[..., 2]),
            )
            raw = np.sqrt((dl * m0) ** 2 + (dc * m1) ** 2 + (dh * m2) ** 2)
            maximum = _deltae_max((m0, m1, m2))
    elif name == "lch":
        l_img, c_img, h_img = rgb_to_lch(rgb_image)
        l_tgt, c_tgt, h_tgt = rgb_to_lch(rgb_target)
        dh = np.abs(h_img - h_tgt)
        dh = np.where(dh >= 180.0, 360.0 - dh, dh)
        c_max = np.maximum(c_img, c_tgt)
        dh = np.where((c_img < 0.4) | (c_tgt < 0.4), 0.0, dh * c_max / 142.0)
        dl = l_img - l_tgt
        dc = c_img - c_tgt
        raw = np.sqrt((dl * m0) ** 2 + (dc * m1) ** 2 + (dh * m2) ** 2)
        maximum = np.sqrt((100.0 * m0) ** 2 + (142.0 * m1) ** 2 + (180.0 * m2) ** 2)
    else:
        raise ValueError(f"Unknown color metric: {metric}")
    if maximum <= 0:
        return np.zeros(image.shape[:2], dtype=np.float64)
    return np.clip(raw / maximum * 100.0, 0.0, 100.0)
